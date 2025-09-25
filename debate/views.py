from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q, Sum
from django.utils import timezone
import json
from datetime import timedelta

from .models import (
    DebateSession, PromptConfiguration, DebateMessage,
    Evaluation, DebateStatistics
)
from .ai_clients import DebateManager


def index(request):
    """Main page with debate creation form"""
    recent_debates = DebateSession.objects.all()[:5]

    context = {
        'recent_debates': recent_debates,
    }
    return render(request, 'debate/index.html', context)


def create_debate(request):
    """Create a new debate session"""
    if request.method == 'POST':
        topic = request.POST.get('topic')
        user_prompt = request.POST.get('user_prompt')
        ai1_prompt = request.POST.get('ai1_prompt', '')
        ai2_prompt = request.POST.get('ai2_prompt', '')
        max_rounds = int(request.POST.get('max_rounds', 5))

        # Create debate session
        session = DebateSession.objects.create(
            topic=topic,
            max_rounds=max_rounds
        )

        # Create prompt configuration
        debate_manager = DebateManager()
        PromptConfiguration.objects.create(
            session=session,
            ai1_prompt=ai1_prompt or debate_manager.default_ai1_prompt,
            ai2_prompt=ai2_prompt or debate_manager.default_ai2_prompt,
            user_prompt=user_prompt
        )

        # Create statistics record
        DebateStatistics.objects.create(session=session)

        return redirect('debate_room', session_id=session.session_id)

    return render(request, 'debate/create.html')


def debate_room(request, session_id):
    """Live debate room"""
    session = get_object_or_404(DebateSession, session_id=session_id)
    messages = session.messages.all()

    context = {
        'session': session,
        'messages': messages,
        'prompt_config': session.prompt_config,
        'statistics': getattr(session, 'statistics', None),
        'can_continue': session.status == 'ongoing' and session.current_round < session.max_rounds
    }
    return render(request, 'debate/debate_room.html', context)


@require_POST
def conduct_round(request, session_id):
    """Conduct one round of debate via AJAX"""
    session = get_object_or_404(DebateSession, session_id=session_id)

    if session.status != 'ongoing' or session.current_round >= session.max_rounds:
        return JsonResponse({
            'success': False,
            'error': 'Debate has ended or reached maximum rounds'
        })

    debate_manager = DebateManager()
    prompt_config = session.prompt_config

    # Build debate context
    existing_messages = session.messages.all()
    messages = []
    for msg in existing_messages:
        role = "assistant" if msg.ai_type in ['ai1', 'ai2'] else "user"
        messages.append({"role": role, "content": msg.message})

    debate_context = {
        "topic": session.topic,
        "user_prompt": prompt_config.user_prompt,
        "ai1_prompt": prompt_config.ai1_prompt,
        "ai2_prompt": prompt_config.ai2_prompt,
        "messages": messages
    }

    # Conduct round
    session.current_round += 1
    starting_ai = "ai1" if session.current_round % 2 == 1 else "ai2"
    results = debate_manager.conduct_round(debate_context, starting_ai=starting_ai)

    # Save messages
    created_messages = []
    for msg_data in results.get('round_messages', []):
        msg = DebateMessage.objects.create(
            session=session,
            ai_type=msg_data['ai_type'],
            message=msg_data['message'],
            round_number=session.current_round,
            token_count=msg_data.get('token_count'),
            response_time=msg_data.get('response_time')
        )
        created_messages.append({
            'ai_type': msg.ai_type,
            'message': msg.message,
            'round_number': msg.round_number,
            'timestamp': msg.timestamp.isoformat()
        })

    # Update statistics
    stats = session.statistics
    stats.total_messages = session.messages.count()
    stats.ai1_messages = session.messages.filter(ai_type='ai1').count()
    stats.ai2_messages = session.messages.filter(ai_type='ai2').count()

    total_tokens = session.messages.filter(token_count__isnull=False).aggregate(total=Sum('token_count'))
    stats.total_tokens = total_tokens['total'] or 0

    response_times = session.messages.filter(response_time__isnull=False).values_list('response_time', flat=True)
    if response_times:
        stats.average_response_time = sum(response_times) / len(response_times)

    stats.save()

    # Update session
    if session.current_round >= session.max_rounds:
        session.status = 'completed'
        if stats:
            stats.debate_duration = timezone.now() - session.created_at
            stats.save()

    session.save()

    return JsonResponse({
        'success': True,
        'messages': created_messages,
        'current_round': session.current_round,
        'status': session.status,
        'can_continue': session.status == 'ongoing' and session.current_round < session.max_rounds
    })


def evaluate_debate(request, session_id):
    """Evaluate a completed debate"""
    session = get_object_or_404(DebateSession, session_id=session_id)

    if request.method == 'POST':
        score = int(request.POST.get('score', 5))
        winner = request.POST.get('winner', 'tie')
        comment = request.POST.get('comment', '')
        ai1_score = int(request.POST.get('ai1_score', 5))
        ai2_score = int(request.POST.get('ai2_score', 5))

        Evaluation.objects.create(
            session=session,
            score=score,
            winner=winner,
            comment=comment,
            ai1_score=ai1_score,
            ai2_score=ai2_score,
            created_by=request.user.username if request.user.is_authenticated else 'Anonymous'
        )

        return redirect('debate_room', session_id=session.session_id)

    # Auto-evaluate if needed
    messages = list(session.messages.all().values())
    if messages:
        debate_manager = DebateManager()
        auto_eval = debate_manager.evaluate_debate(messages)
    else:
        auto_eval = {}

    context = {
        'session': session,
        'auto_evaluation': auto_eval,
        'existing_evaluations': session.evaluations.all()
    }
    return render(request, 'debate/evaluate.html', context)


def history(request):
    """View debate history"""
    query = request.GET.get('q', '')
    status_filter = request.GET.get('status', '')
    sort_by = request.GET.get('sort', '-created_at')

    debates = DebateSession.objects.all()

    if query:
        debates = debates.filter(
            Q(topic__icontains=query) |
            Q(prompt_config__user_prompt__icontains=query)
        )

    if status_filter:
        debates = debates.filter(status=status_filter)

    debates = debates.order_by(sort_by)

    # Pagination
    paginator = Paginator(debates, 10)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)

    context = {
        'page_obj': page_obj,
        'query': query,
        'status_filter': status_filter,
        'sort_by': sort_by
    }
    return render(request, 'debate/history.html', context)


def statistics(request):
    """View overall statistics"""
    total_debates = DebateSession.objects.count()
    completed_debates = DebateSession.objects.filter(status='completed').count()
    total_messages = DebateMessage.objects.count()

    avg_eval = Evaluation.objects.aggregate(
        avg_score=Avg('score'),
        avg_ai1=Avg('ai1_score'),
        avg_ai2=Avg('ai2_score')
    )

    winner_stats = Evaluation.objects.values('winner').annotate(count=Count('winner'))

    popular_topics = DebateSession.objects.values('topic').annotate(
        count=Count('topic')
    ).order_by('-count')[:10]

    context = {
        'total_debates': total_debates,
        'completed_debates': completed_debates,
        'total_messages': total_messages,
        'avg_evaluation': avg_eval,
        'winner_stats': winner_stats,
        'popular_topics': popular_topics
    }
    return render(request, 'debate/statistics.html', context)
