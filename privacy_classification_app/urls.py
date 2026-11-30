
'''
urlpatterns = [
    path('classify/', ClassifyPolicyView.as_view(), name='classify'),
    path('classify-paragraph/', ClassifyParagraphView.as_view(), name='classify_paragraph'),
    path('classify-ui', classify_and_show, name='classify_ui'),
    path('extract-attributes/', extract_attributes_view, name='extract_attributes'),

    path('api/classify-url/', ClassifyURLView.as_view(), name='classify_url'),
    path('api/classify-paragraph/', ClassifyParagraphView.as_view(), name='classify_paragraph'),
    path('api/extract-attributes/', ExtractAttributesView.as_view(), name='extract_attributes_api'),
    path('api/summary-personal-info/', PersonalInfoSummaryView.as_view(), name='summary_personal_info'),
    path('api/collected-pit/', CollectedPersonalInfoView.as_view(), name='collected_pit'),
]
'''

from django.urls import path
from .views import ClassifyPolicyView, ClassifyParagraphView, classify_and_show, extract_attributes_view
from .views_api import ClassifyURLView, ClassifyParagraphView, ExtractAttributesView, PersonalInfoSummaryView, CollectedPersonalInfoView
from .views_api import FilterSentencesByPITView
from .views import test_filter_sentences_page

from .views_api_cached import ExtractAttributesCachedView, CollectedAndSharedDetailedView
from privacy_classification_app.views import index
from .views_api_cached import AnalyzeAndStoreView
from .views_annotation import AnnotationQuestionsView, AnnotationAnswerView, AnnotationExportView
from .views_user_question import UserQuestionFromDBView
from .views_user_question import result_view
from .views_user_question import question_form_view

urlpatterns = [
    path('classify-url/', ClassifyURLView.as_view(), name='classify_url'),
    path('classify-paragraph/', ClassifyParagraphView.as_view(), name='classify_paragraph'),
    path('extract-attributes-api/', ExtractAttributesView.as_view(), name='extract_attributes_api'),
    path('summary-personal-info/', PersonalInfoSummaryView.as_view(), name='summary_personal_info'),
    path('collected-pit/', CollectedPersonalInfoView.as_view(), name='collected_pit'),
    path('filter-sentences-by-pit/', FilterSentencesByPITView.as_view(), name='filter-sentences-by-pit'),
    path('test/filter-sentences/', test_filter_sentences_page, name='test_filter_sentences_page'),

    path("extract-attributes-cached/", ExtractAttributesCachedView.as_view(), name="extract_attributes_cached"),
    path('collected-and-shared-detailed/', CollectedAndSharedDetailedView.as_view(), name='collected_and_shared_detailed'),

    path("analyze-and-store/", AnalyzeAndStoreView.as_view(), name="analyze_and_store"),

    path("user-question-from-db/", UserQuestionFromDBView.as_view(), name="user_question_from_db"),

    path("annotation-questions/", AnnotationQuestionsView.as_view(), name="annotation_questions"),
    path("annotation-answers/", AnnotationAnswerView.as_view(), name="annotation_answers"),
    path("annotations/export/", AnnotationExportView.as_view(), name="annotations_export"),

    path("question-form/", question_form_view, name="question_form"),
    path("result/", result_view, name="result"),

    path('', index, name='index'),

]


