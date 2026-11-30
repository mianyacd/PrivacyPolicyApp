# privacy_classification_app/services/analysis_manager.py

from django.db import transaction

from ..models import PolicyCache, AnalyzedSentence
from ..utils import extract_last_updated_from_html
from ..views import fetch_policy_html, extract_paragraphs_from_url, PolicyFetchError
from .privacy_pipeline import analyze_paragraphs, build_result, SCHEMA_VERSION


def analyze_and_store_pipeline(url, html=None):
    """
    分析隐私政策并存库，返回前端使用的 JSON（带缓存）。

    html: 可选。调用方（例如浏览器扩展）已经拿到的页面 HTML；
          提供时不再由后端抓取，适用于拦截服务器抓取的网站。

    缓存规则：URL 已缓存、格式版本一致、且页面上的更新日期没变，则直接返回缓存。
    页面抓取失败但有缓存时，返回缓存；没有缓存则抛出 PolicyFetchError。
    """
    cached = PolicyCache.objects.filter(url=url).first()

    if html is None:
        try:
            html = fetch_policy_html(url)
        except PolicyFetchError:
            if cached:
                return cached.cached_result
            raise

    last_updated = extract_last_updated_from_html(html)

    if (cached
            and cached.cached_result.get("schema") == SCHEMA_VERSION
            and cached.last_updated_date == last_updated):
        return cached.cached_result

    paragraphs = extract_paragraphs_from_url(url, html=html)
    records, paragraph_labels = analyze_paragraphs(paragraphs)
    result = build_result(url, records, paragraphs, paragraph_labels)

    with transaction.atomic():
        PolicyCache.objects.update_or_create(
            url=url,
            defaults={"cached_result": result, "last_updated_date": last_updated},
        )
        AnalyzedSentence.objects.filter(url=url).delete()
        AnalyzedSentence.objects.bulk_create([
            AnalyzedSentence(
                url=url,
                category=r["category"],
                sentence=r["sentence"],
                attribute="Personal Information Type",
                span=r["pit_span"],
                predicted_value=r["pit_value"],
                does_or_not_value=r["does_value"],
                does_or_not_span=r["does_span"],
                purpose_value=r["purpose_value"],
                purpose_span=r["purpose_span"],
                third_party_entity=r["third_party_entity_value"],
                confidence=r["pit_confidence"],
            )
            for r in records
        ])

    return result
