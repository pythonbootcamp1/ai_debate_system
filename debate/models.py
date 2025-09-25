from django.db import models
import uuid
from django.utils import timezone


class DebateSession(models.Model):
    STATUS_CHOICES = [
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('paused', 'Paused'),
    ]

    session_id = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    topic = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='ongoing')
    max_rounds = models.IntegerField(default=5)
    current_round = models.IntegerField(default=0)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.topic[:50]} - {self.session_id}"


class PromptConfiguration(models.Model):
    session = models.OneToOneField(DebateSession, on_delete=models.CASCADE, related_name='prompt_config')
    ai1_prompt = models.TextField(help_text="System prompt for AI1 (Positive stance)")
    ai2_prompt = models.TextField(help_text="System prompt for AI2 (Negative stance)")
    user_prompt = models.TextField(help_text="Initial user prompt that started the debate")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Prompts for session {self.session.session_id}"


class DebateMessage(models.Model):
    AI_CHOICES = [
        ('ai1', 'AI1 (Positive)'),
        ('ai2', 'AI2 (Negative)'),
        ('user', 'User'),
    ]

    session = models.ForeignKey(DebateSession, on_delete=models.CASCADE, related_name='messages')
    ai_type = models.CharField(max_length=10, choices=AI_CHOICES)
    message = models.TextField()
    round_number = models.IntegerField()
    timestamp = models.DateTimeField(auto_now_add=True)
    token_count = models.IntegerField(null=True, blank=True)
    response_time = models.FloatField(null=True, blank=True, help_text="Response time in seconds")

    class Meta:
        ordering = ['round_number', 'timestamp']

    def __str__(self):
        return f"{self.ai_type} - Round {self.round_number}: {self.message[:50]}"


class Evaluation(models.Model):
    session = models.ForeignKey(DebateSession, on_delete=models.CASCADE, related_name='evaluations')
    score = models.IntegerField(help_text="Score from 1 to 10")
    winner = models.CharField(max_length=10, choices=[('ai1', 'AI1'), ('ai2', 'AI2'), ('tie', 'Tie')], null=True, blank=True)
    comment = models.TextField()
    ai1_score = models.IntegerField(null=True, blank=True, help_text="AI1 performance score")
    ai2_score = models.IntegerField(null=True, blank=True, help_text="AI2 performance score")
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Evaluation for {self.session.session_id} - Score: {self.score}"


class DebateStatistics(models.Model):
    session = models.OneToOneField(DebateSession, on_delete=models.CASCADE, related_name='statistics')
    total_messages = models.IntegerField(default=0)
    ai1_messages = models.IntegerField(default=0)
    ai2_messages = models.IntegerField(default=0)
    total_tokens = models.IntegerField(default=0)
    ai1_tokens = models.IntegerField(default=0)
    ai2_tokens = models.IntegerField(default=0)
    average_response_time = models.FloatField(default=0.0)
    debate_duration = models.DurationField(null=True, blank=True)

    def __str__(self):
        return f"Stats for {self.session.session_id}"
