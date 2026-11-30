from rest_framework.views import APIView
from rest_framework.response import Response
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from .models import AnalyzedSentence
from .views import PolicyFetchError
from .services.analysis_manager import analyze_and_store_pipeline

FIRST_PARTY = "First Party Collection/Use"
THIRD_PARTY = "Third Party Sharing/Collection"

QUESTIONS = {
    "conflict_statement": "Does this privacy policy contain any conflict statement?",
    "third_party_sharing": "What personal information is shared with third parties?",
}


def answer_question(url, question_type):
    """
    根据 AnalyzedSentence 表里的结构化数据回答问题。
    该 URL 还没分析过（或缓存是旧格式）时会先分析并存库。
    """
    analyze_and_store_pipeline(url)

    if question_type == "conflict_statement":
        # First Party 中同一类个人信息既出现 "Does" 又出现 "Does Not"
        records = AnalyzedSentence.objects.filter(
            url=url, category=FIRST_PARTY, attribute="Personal Information Type"
        )
        values_by_type = {}
        for r in records:
            if r.predicted_value:
                values_by_type.setdefault(r.predicted_value, set()).add(r.does_or_not_value)
        conflicts = sorted(k for k, v in values_by_type.items() if "Does" in v and "Does Not" in v)
        return {
            "question": QUESTIONS[question_type],
            "answer": "Yes" if conflicts else "No",
            "conflicting_attributes": conflicts,
        }

    if question_type == "third_party_sharing":
        records = AnalyzedSentence.objects.filter(
            url=url, category=THIRD_PARTY, attribute="Personal Information Type",
            does_or_not_value="Does",
        )
        return {
            "question": QUESTIONS[question_type],
            "shared_info": [
                {
                    "personal_info": r.predicted_value,
                    "third_party": r.third_party_entity or "Not specified",
                    "sentence": r.sentence,
                }
                for r in records if r.predicted_value
            ],
        }

    return None


@method_decorator(csrf_exempt, name='dispatch')
class UserQuestionFromDBView(APIView):
    """
    输入: { "url": ..., "question_type": "conflict_statement" | "third_party_sharing" }
    输出: 根据结构化数据分析用户问题
    """
    def post(self, request):
        url = request.data.get("url")
        question_type = request.data.get("question_type")

        if not url or not question_type:
            return Response({"error": "Missing 'url' or 'question_type'"}, status=400)
        if question_type not in QUESTIONS:
            return Response({"error": "Unsupported question_type"}, status=400)

        return Response(answer_question(url, question_type))


def result_view(request):
    policy_url = request.GET.get("policyUrl", "")
    question_type = request.GET.get("type", "")

    context = {"policy_url": policy_url, "question_type": question_type}

    if not policy_url or question_type not in QUESTIONS:
        context["error"] = "Missing policy URL or unsupported question type."
    else:
        try:
            context.update(answer_question(policy_url, question_type))
        except PolicyFetchError as e:
            context["error"] = str(e.detail)

    return render(request, "privacy_classification_app/question_result.html", context)


def question_form_view(request):
    url = request.GET.get("url", "")
    return render(request, "privacy_classification_app/question_form.html", {"url": url})
