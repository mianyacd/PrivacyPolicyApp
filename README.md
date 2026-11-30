# Privacy Policy Analyzer

A tool that reads a website's privacy policy and shows, in a few seconds of reading, what personal information the site collects, what it shares and with whom, and which topics the policy covers. Every statement the tool makes links back to the sentence in the policy it came from.

![Results page: at-a-glance cards, information flow diagram, and the full policy text](docs/screenshot.png)

## What it shows

The results page has three layers, from fastest to most detailed:

1. **At a glance.** One flip card per type of personal information (contact details, location, cookies and trackers, …), marked as collected by the site, shared with others, or both. The back of a card gives examples from the policy, the stated purposes, and who the information is shared with. A second row of cards shows whether the policy covers seven further topics: user choices, access and deletion, data retention, data security, Do Not Track, specific audiences, and policy changes.
2. **Information flow.** A diagram from *you*, through each type of information, to where it goes: the website itself, or a kind of third party. Line thickness is the number of sentences that describe the flow.
3. **Full policy text.** The policy with the supporting sentences highlighted. Clicking any card, flow, or category jumps to the sentences behind it.

4. **Help improve the model.** The tool keeps the model's confidence for every prediction. For the predictions it is least sure about, the results page offers a short yes / no quiz ("Is the highlighted part about your contact details?"). If the answer is "no", one more tap says what it is about instead. Answers are stored anonymously. A single answer changes nothing: a prediction counts as settled only when at least 3 people gave a definite answer and at least 70% of them agree (both configurable). Only settled items are exported as training data, and retraining is a separate offline step.

The same analysis is available through a JSON API and a Chrome extension.

## How it works

```
policy page ─► paragraphs ─► paragraph classifier ─► sentence splitting ─► span extraction ─► value classifiers ─► JSON
```

| Step | Model | Output |
|---|---|---|
| Paragraph classification | BERT, multi-label | One or more of the 10 OPP-115 data practice categories per paragraph |
| Span extraction | SpanBERT, extractive QA | For each sentence in a first-party or third-party paragraph: the text spans for *personal information type*, *does / does not*, *purpose*, and *third-party entity* |
| Personal information type | BERT classifier | 14 types (Contact, Location, Financial, Health, …) |
| Purpose | BERT classifier | 10 purposes (Advertising, Analytics/Research, …) |
| Does / Does Not | BERT classifier | Whether the sentence says the practice happens or does not |
| Third-party entity | BERT classifier | 6 kinds of recipient (Named third party, Other users, Public, …) |

All models run locally inside the backend process. No policy text is sent to an external service.

## Repository layout

| Path | Contents |
|---|---|
| `PrivacyPolicyApp/`, `privacy_classification_app/` | Backend (Django + Django REST Framework): models, analysis pipeline, API, result cache |
| `frontend/` | Web frontend (a separate Django project that calls the backend API) |
| `extension/` | Chrome extension (side panel) that analyzes the page you are viewing |

## Quick start

Requirements: Python 3.12, about 4 GB of free memory, and about 3.5 GB of disk for the models (downloaded on first start).

```bash
git clone <this repository>
cd PrivacyPolicyApp
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env        # then edit .env, see "Models" below
.venv/bin/python manage.py migrate
```

Start the backend (port 8000) and the frontend (port 8001) in two terminals:

```bash
.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
```

```bash
cd frontend
../.venv/bin/python manage.py runserver 127.0.0.1:8001 --noreload
```

Open <http://127.0.0.1:8001>, enter the URL of a privacy policy, and press **Go**.

The frontend finds the backend through the `BACKEND_URL` environment variable (default `http://127.0.0.1:8000`).

### Models

The six models are loaded from one Hugging Face model repository, one sub-folder per model. Configure it in `.env`:

| Variable | Meaning |
|---|---|
| `HF_MODEL_REPO` | Model repository id. Optional; a default is set in `PrivacyPolicyApp/settings.py`. |
| `HF_TOKEN` | Hugging Face access token. Only needed if the model repository is private. |
| `ANNOTATION_MIN_VOTES` | Definite answers needed before a prediction is settled (default 3). |
| `ANNOTATION_MIN_AGREEMENT` | Share of those answers that must agree (default 0.7). |

### Chrome extension

1. Open `chrome://extensions` and turn on **Developer mode**.
2. Choose **Load unpacked** and select the `extension/` folder.
3. Open a privacy policy, click the extension icon, and press the button in the side panel.

The extension sends the page you are viewing to the backend, so it also works on sites that refuse requests from servers. The backend address is the `API_BASE` constant at the top of `extension/panel.js`.

## API

All endpoints accept and return JSON. The main one:

### `POST /api/collected-and-shared-detailed/`

```json
{ "url": "https://example.com/privacy" }
```

Optional field `html`: the page's HTML. When present, the backend analyzes it instead of fetching the URL.

Response (shortened):

```json
{
  "url": "https://example.com/privacy",
  "first_party_collected": [
    {
      "attribute": "Contact",
      "details": [
        {
          "span": "email address",
          "confidence": 0.98,
          "sentence": "When you create an account, we collect your email address.",
          "paragraph_index": 4,
          "does_or_not": { "value": "Does", "span": "we collect your email address" },
          "purpose": { "value": "Basic service/feature", "span": "create an account" }
        }
      ]
    }
  ],
  "third_party_shared": [
    {
      "attribute": "Contact",
      "details": [
        {
          "span": "email address",
          "sentence": "We share your email address with our advertising partners.",
          "paragraph_index": 9,
          "does_or_not": { "value": "Does", "span": "We share your email address" },
          "purpose": { "value": "Advertising", "span": "advertising partners" },
          "third_party": { "value": "Unnamed third party", "span": "advertising partners" }
        }
      ]
    }
  ],
  "paragraphs": ["…full policy text, one string per paragraph…"],
  "paragraph_labels": [["First Party Collection/Use"], ["Data Security"]]
}
```

`first_party_collected` and `third_party_shared` contain only statements classified as "does". `confidence` is the model's probability for the information type. `paragraph_index` points into `paragraphs`, and `paragraph_labels[i]` holds the categories of `paragraphs[i]`.

Results are cached per URL and re-computed when the "last updated" date on the page changes. If a page cannot be fetched, the endpoint returns HTTP 502 with a message, or the cached result if one exists.

### Other endpoints

| Endpoint | Purpose |
|---|---|
| `POST /api/classify-url/` | Category labels for every paragraph of a policy |
| `POST /api/classify-paragraph/` | Category labels for one paragraph (`{"paragraph": "…"}`) |
| `POST /api/extract-attributes-api/` | Extracted spans and predicted values for every sentence |
| `POST /api/collected-pit/` | Just the lists of collected and shared information types |
| `POST /api/filter-sentences-by-pit/` | Sentences about one information type (`{"url", "pit_value", "include"}`) |
| `POST /user-question-from-db/` | Answers to two fixed questions (`question_type`: `conflict_statement` or `third_party_sharing`) |
| `POST /api/annotation-questions/` | The predictions the model is least sure about for a policy and that are not settled yet (`{"url", "limit", "max_confidence"}`; default: confidence at most 0.85), least-answered first. Each comes with the model's next guesses as `alternatives`. |
| `POST /api/annotation-answers/` | Store one answer (`{"url", "sentence", "span", "proposed_value", "answer"}` with `answer` = `yes`, `no` or `unsure`; with `no`, optionally `corrected_value`: the right type, or `Not personal information`). Nothing about the person answering is stored. |
| `GET /api/annotations/export/` | Answers aggregated per prediction, with a `status` (`pending`, `confirmed`, `corrected`, `rejected`) and the agreed `label`. `?settled=1` returns only confirmed and corrected items, i.e. training data; `?url=` limits it to one policy. |

## Performance

Measured on an Apple M1 Pro laptop, CPU only: a policy of 25 to 63 paragraphs takes 10 to 13 seconds to analyze the first time. Later requests for the same URL are served from the cache in under a second. The backend process uses about 3.4 GB of memory.

## Limitations

- The tool reports what the models extract, and the models make mistakes. Some extracted examples are not personal information, and a topic shown as "Not found" may still be covered by the policy. This is why every item links to its source text.
- Only paragraph (`<p>`) text is analyzed. Headings, lists, and tables in a policy are not read.
- Policies must be in English.
- Sites that block automated requests cannot be analyzed from the web frontend; use the Chrome extension for those.
- The conflict check is coarse: it reports a type of information that appears in both a "does" and a "does not" statement, which also happens in policies that are consistent.

## License

Released under the MIT License. See [LICENSE](LICENSE).
