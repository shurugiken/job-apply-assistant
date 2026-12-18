# Job Apply Assistant

## What it does

Screen a local job list. Pick one job. The assistant prepares a letter and fills
approved answers in a browser. You decide whether to press Submit.

![Local Northwind Clinic form with six filled fields and an open start date](docs/demo.png)

## How it works

1. Read a JSON array or CSV with a header. Each job needs a unique lowercase
   `id`, `employer`, `title`, `place`, `lane`, `hourly`, `adapter` and `url`.
   You can add `phone`, `contact` and `description`. Use the low end of the
   hourly pay range. A lane is a field of work, such as IT.
2. Check the pay floor, then the allowed places and lanes in the YAML sheet.
   Places and lanes must match the list exactly, ignoring case and outer spaces.
   An optional model can rule out a remaining job.
3. Match question patterns to whole labels. Case, extra spaces and required
   markers are ignored. Add each accepted wording to `question_patterns`.
   Give every entry a unique key, an approved answer, `source: owner-approved`
   and the approval date. Keep the `name` entry for the signature. Keep the
   `cover` entry with `"{draft}"` to fill the cover letter field.
4. Use one factual sentence per resume line. The template uses the first two
   lines, your approved name, and the job title and employer. Check all facts.
5. Fill empty fields, outline them in green and save a screenshot. The `ask`
   list names questions for you. Fill those yourself. A bot check stops the run.

## Quick start

Use Python 3.12. Run these commands from the project folder in a fresh environment.

```sh
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m job_apply_assistant demo
```

The demo serves a fictional form on 127.0.0.1. After setup it works offline.
Review Jordan Rivera's answers. Close the browser to finish. The demo saves
`north.png`, `north.txt` and `ledger.sqlite3` in `demo-output/`.
Use `--headless` for a screenshot without a window. This also happens when
standard input or output is redirected. Repeat runs number the new files.

Copy the three files from `examples/` to `private/` and replace the examples
with your own data. The example links are placeholders. Use the final HTTPS
form URL for the selected adapter. Check the domain and job before filling.

```sh
python -m job_apply_assistant validate private/answers.yaml
python -m job_apply_assistant screen private/jobs.json --sheet private/answers.yaml
python -m job_apply_assistant review private/jobs.json north --sheet private/answers.yaml --resume private/resume.txt
```

Replace `north` with the ID you picked. A review writes a letter, a PNG on
success, and a SQLite history in `review/`. The browser waits for you to close it.
Drafts say "Not applied". Only after you apply, record the outcome yourself.
The export includes drafts and stops. Check the result column before using it.

```sh
python -m job_apply_assistant record north --method "Online" --result "Awaiting reply"
python -m job_apply_assistant export
python -m job_apply_assistant export --out demo-output
```

The file is `job-search.csv` in the selected folder. Dates use your local clock.
Record uses today's date. It works only if the last attempt for that ID is a
pending draft. A later stop or an existing outcome prevents the update.
Keep all inputs, screenshots, letters and logs private. The files are unencrypted.

### Optional model

By default there is no model call. To use one, set `JAA_MODEL_KEY` in your
environment. Pass `--provider my_provider:decide` to `screen` or `review`.
Write a trusted local Python module named `my_provider.py` with a function
`decide(task, data, key)`. It calls your chosen model and returns a Python value.

- For `screen`, use `data["job"]` and `data["rules"]`. Return `True` to keep
  the job or `False` to skip it.
- For `cover`, select one to three distinct zero-based indexes from
  `data["facts"]` for `data["job"]`. Return a list such as `[1, 0]`.
  Only the original resume lines can appear as claims. Invalid output stops the run.

The provider runs as local code. Check what it sends and logs before using it.
Keep the key out of files. The demo never loads a provider.

## Use it responsibly

Review every application before you submit it.  
Follow each site's terms.  
Do not mass apply.  
The assistant stops on bot checks. Leave them to the site.

## Current limitations

- The adapters support Greenhouse, Lever, Ashby and SmartRecruiters style
  forms. Use `greenhouse`, `lever`, `ashby` or `smartrecruiters` as the adapter.
  Tests use fictional forms. Layout changes, redirects, embedded forms and slow
  pages can prevent filling. Use a direct link.
- Native text fields and single selects work best. Handle uploads, custom
  controls and existing values yourself. Review the full page for missed fields.
- Sites can see values as they are entered. The assistant never presses Submit.
  A site's own scripts may save work before you submit.
- Set `JAA_CHROMIUM` to a local Chromium executable if needed. On Windows,
  if the expected build is missing, the assistant looks in your configured
  `PLAYWRIGHT_BROWSERS_PATH` for an installed Chromium build. Run
  `python -B -m unittest discover -v` in a clean checkout. The release check
  scans files for private terms and likely credentials. It can flag harmless data.

## What's next

Add more local examples for changing form layouts and multi-language labels.
