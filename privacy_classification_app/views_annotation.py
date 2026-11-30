"""
用户参与标注：把模型最没把握的预测交给用户确认，并保存回答。

- POST annotation-questions/  取某个政策里模型最没把握的几条预测
- POST annotation-answers/    提交一条回答
- GET  annotations/export/    导出汇总后的回答（用于复核和重新训练）
"""
from django.db.models import Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AnalyzedSentence, UserAnnotation
from .views import PolicyFetchError
from .services.analysis_manager import analyze_and_store_pipeline

PIT = "Personal Information Type"
# 对 "Unspecified" 提问没有意义（“这是不是在说‘未指明’？”）
SKIP_VALUES = {"Unspecified", "unknown"}
MAX_QUESTIONS = 10
# 只把置信度不高于这个值的预测当作“模型没把握”拿去问用户
DEFAULT_MAX_CONFIDENCE = 0.85


def _votes(url, sentence, span, proposed_value):
    """这条预测目前收到的回答统计。"""
    counts = UserAnnotation.objects.filter(
        url=url, sentence=sentence, span=span, attribute=PIT, proposed_value=proposed_value
    ).aggregate(
        yes=Count("id", filter=Q(answer="yes")),
        no=Count("id", filter=Q(answer="no")),
        unsure=Count("id", filter=Q(answer="unsure")),
    )
    return counts


@method_decorator(csrf_exempt, name="dispatch")
class AnnotationQuestionsView(APIView):
    """
    输入: { "url": ..., "limit": 5, "max_confidence": 0.85 }
    输出: { "questions": [ {sentence, span, proposed_value, confidence, votes}, ... ] }

    选择规则：只考虑置信度不高于 max_confidence 的预测；
    其中先选回答数最少的，再选模型置信度最低的（不确定性采样），
    这样新的回答会分散到还没人确认过的预测上。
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

        questions = list(candidates.values())
        for q in questions:
            q["votes"] = _votes(url, q["sentence"], q["span"], q["proposed_value"])
        questions.sort(key=lambda q: (sum(q["votes"].values()), q["confidence"]))

        return Response({"url": url, "questions": questions[:limit]})


@method_decorator(csrf_exempt, name="dispatch")
class AnnotationAnswerView(APIView):
    """
    输入: { "url", "sentence", "span", "proposed_value", "answer": "yes" | "no" | "unsure" }
    输出: { "saved": true, "votes": {yes, no, unsure} }

    只接受针对已有预测的回答，避免写入任意内容。不记录回答者的任何信息。
    """
    def post(self, request):
        data = request.data
        url, sentence, span = data.get("url"), data.get("sentence"), data.get("span")
        proposed_value, answer = data.get("proposed_value"), data.get("answer")

        if not all([url, sentence, span, proposed_value, answer]):
            return Response({"error": "Missing field"}, status=400)
        if answer not in dict(UserAnnotation.ANSWERS):
            return Response({"error": "'answer' must be yes, no or unsure"}, status=400)

        prediction = AnalyzedSentence.objects.filter(
            url=url, sentence=sentence, span=span, attribute=PIT, predicted_value=proposed_value
        ).order_by("confidence").first()
        if prediction is None:
            return Response({"error": "No such prediction for this URL"}, status=404)

        UserAnnotation.objects.create(
            url=url, sentence=sentence, span=span, attribute=PIT,
            proposed_value=proposed_value, answer=answer,
            model_confidence=prediction.confidence,
        )
        return Response({"saved": True, "votes": _votes(url, sentence, span, proposed_value)})


class AnnotationExportView(APIView):
    """
    汇总后的回答，每条预测一行：
    { url, sentence, span, attribute, proposed_value, model_confidence, yes, no, unsure }
    """
    def get(self, request):
        rows = (
            UserAnnotation.objects
            .values("url", "sentence", "span", "attribute", "proposed_value")
            .annotate(
                yes=Count("id", filter=Q(answer="yes")),
                no=Count("id", filter=Q(answer="no")),
                unsure=Count("id", filter=Q(answer="unsure")),
            )
            .order_by("url", "sentence")
        )
        url = request.query_params.get("url")
        if url:
            rows = rows.filter(url=url)
        return Response({"annotations": list(rows)})
