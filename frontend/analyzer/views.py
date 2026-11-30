from django.shortcuts import render, redirect
from django.http import JsonResponse
import json
import requests
from urllib.parse import unquote
import base64
from requests.exceptions import Timeout
import time
import os

# Backend (PrivacyPolicyApp) address; override with the BACKEND_URL env var
BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")

def home(request):
    return render(request, 'home.html')


def _forward_json(request, backend_path):
    """Pass a JSON POST from the page on to the backend and return its JSON answer."""
    if request.method != "POST":
        return JsonResponse({"error": "POST only"}, status=405)
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return JsonResponse({"error": "Invalid JSON"}, status=400)
    try:
        response = requests.post(BACKEND_URL + backend_path, json=payload, timeout=600)
        return JsonResponse(response.json(), status=response.status_code, safe=False)
    except (requests.exceptions.RequestException, ValueError) as e:
        return JsonResponse({"error": f"Could not reach the analysis service: {e}"}, status=502)


def quiz_questions(request):
    """The predictions the model is least sure about, for the "help us improve" quiz."""
    return _forward_json(request, "/api/annotation-questions/")


def quiz_answer(request):
    """Save one anonymous yes / no / not sure answer."""
    return _forward_json(request, "/api/annotation-answers/")

def result(request):
    """
    Analyze one privacy policy and show it as: categories on the left
    (first party / third party), the full policy text on the right.
    One backend call returns everything; the page does the rest in the browser.
    """
    if request.method != "POST":
        return redirect("home")

    url_to_check = (request.POST.get("url") or "").strip()
    if url_to_check and not url_to_check.lower().startswith(("http://", "https://")):
        url_to_check = "https://" + url_to_check

    analysis = None
    error = None
    try:
        response = requests.post(
            BACKEND_URL + "/api/collected-and-shared-detailed/",
            json={"url": url_to_check},
            timeout=600,
        )
        payload = response.json()
        if response.ok:
            analysis = payload
        else:
            error = payload.get("message") or payload.get("error") or f"Backend returned HTTP {response.status_code}"
    except (requests.exceptions.RequestException, ValueError) as e:
        error = f"Could not reach the analysis service: {e}"

    return render(request, "results.html", {
        "entered_url": url_to_check,
        "analysis": analysis,
        "error": error,
    })


# def label_detail(request, label):
#     import base64

#     decoded_label = base64.urlsafe_b64decode(label).decode()
#     paragraphs = request.session.get('api_data', [])
#     matching_texts = [p["text"] for p in paragraphs if decoded_label in p.get("predicted_labels", [])]
#     count_paragraphs = len(matching_texts)
#     total_words = sum(len(text.split()) for text in matching_texts)
#     words_per_minute = 200
#     reading_time_minutes = max(1, round(total_words / words_per_minute))  # minimum 1 minute

#     return render(request, "label_detail.html", {
#         "label": decoded_label,
#         "texts": matching_texts,
#         "count_paragraphs": count_paragraphs,
#         "total_words": total_words,
#         "reading_time_minutes": reading_time_minutes,
#     })


def label_detail(request, party, label):
    import base64
    import requests

    decoded_label = base64.urlsafe_b64decode(label).decode()
    paragraphs = request.session.get('api_data', [])

    # Filter based on party type
    matching_texts = []
    for p in paragraphs:
        if decoded_label in p.get("predicted_labels", []):
            if party == 'first' and p.get("party") == "first":
                matching_texts.append(p["text"])
            elif party == 'third' and p.get("party") == "third":
                matching_texts.append(p["text"])

    # If nothing found locally, use API fallback
    if not matching_texts:
        try:
            api_url = BACKEND_URL + "/api/filter-sentences-by-pit/"
            entered_url = request.session.get("entered_url", "")
            response = requests.post(api_url, json={
                "url": entered_url,
                "pit_value": decoded_label,
                "include": [party]
            })
            response.raise_for_status()
            api_data = response.json()
            matching_texts = [item.get("highlighted_html", item.get("sentence", "")) for item in api_data.get("matched_sentences", [])]
        except requests.exceptions.RequestException as e:
            matching_texts = [f"Error fetching data: {str(e)}"]

    count_paragraphs = len(matching_texts)
    total_words = sum(len(text.split()) for text in matching_texts)
    words_per_minute = 200
    reading_time_minutes = max(1, round(total_words / words_per_minute))  # min 1 minute

    return render(request, "label_detail.html", {
        "label": decoded_label,
        "texts": matching_texts,
        "party": party,
        "count_paragraphs": count_paragraphs,
        "total_words": total_words,
        "reading_time_minutes": reading_time_minutes,
    })
