"""
用户参与标注：把模型最没把握的预测交给用户确认，并保存回答。

- POST annotation-questions/  取某个政策里模型最没把握、且还没有定论的几条预测
- POST annotation-answers/    提交一条回答（答 "no" 时可以附上正确的类型）
- GET  annotations/export/    导出汇总后的回答；?settled=1 只导出有定论的，可直接用于训练

什么算“有定论”（见 consensus()）：一个人的回答不会改变任何东西。至少要有
ANNOTATION_MIN_VOTES 个明确回答（"unsure" 不算），并且其中至少
ANNOTATION_MIN_AGREEMENT 的比例意见一致。重新训练是离线的批量步骤，不在这里触发。
"""
from collections import Counter, defaultdict

from django.conf import settings
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.response import Response
from rest_framework.views import APIView

from .attribute_predictor import PIT_LABELS, predict_pit_ranking
from .models import AnalyzedSentence, UserAnnotation
from .views import PolicyFetchError
from .services.analysis_manager import analyze_and_store_pipeline

PIT = "Personal Information Type"
NOT_PERSONAL = UserAnnotation.NOT_PERSONAL
# 对 "Unspecified" 提问没有意义（“这是不是在说‘未指明’？”）
SKIP_VALUES = {"Unspecified", "unknown"}
MAX_QUESTIONS = 10
# 只把置信度不高于这个值的预测当作“模型没把握”拿去问用户
DEFAULT_MAX_CONFIDENCE = 0.85
# 答 "no" 之后给用户看的备选类型个数
ALTERNATIVES = 3


def consensus(answers):
    """
    answers: [(answer, corrected_value), ...]，同一条预测收到的全部回答。
    返回 {"yes", "no", "unsure", "status", "label"}：

    - pending    明确回答不够多，或者意见不够一致
    - confirmed  多数人认为模型的类型是对的；label = 模型的类型（由调用方填）
    - corrected  多数人认为不对，并且对正确类型有一致意见；label = 那个类型
    - rejected   多数人认为不对，但对正确类型没有一致意见；label = None
    """
    yes = sum(1 for a, _ in answers if a == "yes")
    no = sum(1 for a, _ in answers if a == "no")
    unsure = sum(1 for a, _ in answers if a == "unsure")
    result = {"yes": yes, "no": no, "unsure": unsure, "status": "pending", "label": None}

    decided = yes + no
    if decided < settings.ANNOTATION_MIN_VOTES:
        return result
    if yes / decided >= settings.ANNOTATION_MIN_AGREEMENT:
        result["status"] = "confirmed"
    elif no / decided >= settings.ANNOTATION_MIN_AGREEMENT:
        result["status"] = "rejected"
        corrections = Counter(c for a, c in answers if a == "no" and c)
        if corrections:
            value, count = corrections.most_common(1)[0]
            # 修正意见同样要够多、够一致（占全部明确回答的比例）
            if count >= settings.ANNOTATION_MIN_VOTES and count / decided >= settings.ANNOTATION_MIN_AGREEMENT:
                result["status"] = "corrected"
                result["label"] = value
    return result


def _answers_by_item(queryset):
    """{(url, sentence, span, proposed_value): [(answer, corrected_value), ...]}"""
    grouped = defaultdict(list)
    for a in queryset.filter(attribute=PIT):
        grouped[(a.url, a.sentence, a.span, a.proposed_value)].append((a.answer, a.corrected_value))
    return grouped


@method_decorator(csrf_exempt, name="dispatch")
class AnnotationQuestionsView(APIView):
    """
    输入: { "url": ..., "limit": 5, "max_confidence": 0.85 }
    输出: { "questions": [ {sentence, span, proposed_value, confidence, alternatives, votes}, ... ] }

    选择规则：只考虑置信度不高于 max_confidence、且还没有定论的预测；
    其中先选回答数最少的，再选模型置信度最低的（不确定性采样），
    这样新的回答会分散到还没人确认过的预测上。
    alternatives 是模型排在后面的几个猜测，用户答 "no" 时作为备选。
    """
    def post(self, request):
        url = request.data.get("url")
        if not url:
            return Response({"error": "Missing 'url'"}, status=400)
        try:
            limit = max(1, min(int(request.data.get("limit", 5)), MAX_QUESTIONS))
            max_confidence = float(request.data.get("max_confidence", DEFAULT_MAX_CONFIDENCE))
        except (TypeError, ValueError):
            return Response({"error": "'limit' and 'max_confidence' must be numbers"}, status=400)

        try:
            analyze_and_store_pipeline(url)
        except PolicyFetchError as e:
            return Response({"error": "Failed to fetch URL", "message": str(e.detail)}, status=502)

        rows = AnalyzedSentence.objects.filter(
            url=url, attribute=PIT, does_or_not_value="Does", confidence__lte=max_confidence
        ).exclude(predicted_value__in=SKIP_VALUES)

        # 同一句话的同一个片段可能在第一方和第三方两个类别下各出现一次，只问一次
        candidates = {}
        for r in rows:
            key = (r.sentence, r.span, r.predicted_value)
            if key not in candidates or r.confidence < candidates[key]["confidence"]:
                candidates[key] = {
                    "sentence": r.sentence,
                    "span": r.span,
                    "proposed_value": r.predicted_value,
                    "confidence": r.confidence,
                }

        answers = _answers_by_item(UserAnnotation.objects.filter(url=url))
        questions = []
        for (sentence, span, proposed), q in candidates.items():
            state = consensus(answers.get((url, sentence, span, proposed), []))
            if state["status"] != "pending":
                continue
            q["votes"] = {k: state[k] for k in ("yes", "no", "unsure")}
            q["alternatives"] = [
                label for label, _ in predict_pit_ranking(span)
                if label != proposed and label not in SKIP_VALUES
            ][:ALTERNATIVES]
            questions.append(q)
        questions.sort(key=lambda q: (sum(q["votes"].values()), q["confidence"]))

        return Response({"url": url, "questions": questions[:limit]})


@method_decorator(csrf_exempt, name="dispatch")
class AnnotationAnswerView(APIView):
    """
    输入: { "url", "sentence", "span", "proposed_value", "answer": "yes" | "no" | "unsure",
            "corrected_value": 可选，仅 answer 为 "no" 时：正确的类型，或 "Not personal information" }
    输出: { "saved": true, "votes": {yes, no, unsure}, "status": ... }

    只接受针对已有预测的回答，避免写入任意内容。不记录回答者的任何信息。
    """
    def post(self, request):
        data = request.data
        url, sentence, span = data.get("url"), data.get("sentence"), data.get("span")
        proposed_value, answer = data.get("proposed_value"), data.get("answer")
        corrected_value = data.get("corrected_value") or None

        if not all([url, sentence, span, proposed_value, answer]):
            return Response({"error": "Missing field"}, status=400)
        if answer not in dict(UserAnnotation.ANSWERS):
            return Response({"error": "'answer' must be yes, no or unsure"}, status=400)
        if corrected_value is not None:
            if answer != "no":
                return Response({"error": "'corrected_value' is only allowed with answer 'no'"}, status=400)
            if corrected_value == proposed_value or corrected_value not in set(PIT_LABELS) | {NOT_PERSONAL}:
                return Response({"error": "Unknown 'corrected_value'"}, status=400)

        prediction = AnalyzedSentence.objects.filter(
            url=url, sentence=sentence, span=span, attribute=PIT, predicted_value=proposed_value
        ).order_by("confidence").first()
        if prediction is None:
            return Response({"error": "No such prediction for this URL"}, status=404)

        UserAnnotation.objects.create(
            url=url, sentence=sentence, span=span, attribute=PIT,
            proposed_value=proposed_value, answer=answer, corrected_value=corrected_value,
            model_confidence=prediction.confidence,
        )
        state = consensus(_answers_by_item(
            UserAnnotation.objects.filter(url=url, sentence=sentence, span=span, proposed_value=proposed_value)
        )[(url, sentence, span, proposed_value)])
        return Response({
            "saved": True,
            "votes": {k: state[k] for k in ("yes", "no", "unsure")},
            "status": state["status"],
        })


class AnnotationExportView(APIView):
    """
    汇总后的回答，每条预测一行：
    { url, sentence, span, attribute, proposed_value, yes, no, unsure, corrections, status, label }

    status / label 的含义见 consensus()。confirmed 的 label 是模型原来的类型。
    ?url=...     只看一个政策
    ?settled=1   只返回 confirmed 和 corrected 的行，即可以放心用于训练的 (span, label)
    """
    def get(self, request):
        queryset = UserAnnotation.objects.all()
        if request.query_params.get("url"):
            queryset = queryset.filter(url=request.query_params["url"])
        settled_only = request.query_params.get("settled") in ("1", "true")

        rows = []
        for (url, sentence, span, proposed), answers in sorted(_answers_by_item(queryset).items()):
            state = consensus(answers)
            if state["status"] == "confirmed":
                state["label"] = proposed
            if settled_only and state["status"] not in ("confirmed", "corrected"):
                continue
            rows.append({
                "url": url, "sentence": sentence, "span": span, "attribute": PIT,
                "proposed_value": proposed,
                "yes": state["yes"], "no": state["no"], "unsure": state["unsure"],
                "corrections": dict(Counter(c for a, c in answers if a == "no" and c)),
                "status": state["status"], "label": state["label"],
            })
        return Response({
            "min_votes": settings.ANNOTATION_MIN_VOTES,
            "min_agreement": settings.ANNOTATION_MIN_AGREEMENT,
            "annotations": rows,
        })
