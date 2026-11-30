from django.db import models

class PolicyCache(models.Model):
    url = models.URLField(unique=True)
    last_updated_date = models.CharField(max_length=100, null=True, blank=True)
    cached_result = models.JSONField()
    last_checked = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.url


class AnalyzedSentence(models.Model):
    url = models.URLField()
    category = models.CharField(max_length=100)  # e.g., "First Party Collection/Use"
    sentence = models.TextField()

    attribute = models.CharField(max_length=100)  # e.g., "Personal Information Type"
    span = models.TextField()
    predicted_value = models.TextField()

    does_or_not_value = models.CharField(max_length=20, null=True, blank=True)
    does_or_not_span = models.TextField(null=True, blank=True)

    purpose_value = models.TextField(null=True, blank=True)
    purpose_span = models.TextField(null=True, blank=True)

    third_party_entity = models.TextField(null=True, blank=True)

    # 模型对 predicted_value 的置信度（softmax 概率），越低越值得请用户确认
    confidence = models.FloatField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.url} | {self.attribute} | {self.predicted_value}"



class UserAnnotation(models.Model):
    """
    一位用户对一条模型预测的回答：“这句话里的这个片段是不是在说 proposed_value？”

    匿名：不记录任何关于回答者的信息。记录本身包含句子和片段，所以政策重新分析
    （AnalyzedSentence 被重建）后仍然可用，可以直接导出用于训练。
    """
    ANSWERS = [("yes", "Yes"), ("no", "No"), ("unsure", "Not sure")]
    NOT_PERSONAL = "Not personal information"

    url = models.URLField()
    sentence = models.TextField()
    span = models.TextField()
    attribute = models.CharField(max_length=100, default="Personal Information Type")
    proposed_value = models.CharField(max_length=100)
    answer = models.CharField(max_length=10, choices=ANSWERS)
    # 回答 "no" 时用户选的正确类型；NOT_PERSONAL 表示“这不是个人信息”；没选则为空
    corrected_value = models.CharField(max_length=100, null=True, blank=True)
    model_confidence = models.FloatField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["url", "attribute", "proposed_value"])]

    def __str__(self):
        return f"{self.proposed_value}? {self.answer} | {self.span[:40]}"
