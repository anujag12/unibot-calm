# Test conversations

Write them here in `.yml` files, one file per topic. These must be your own sentences, not copied from the policy pages.
This shows the shape only; replace everything in angle brackets.

```yaml
- name: <short unique name>
  topic: <for example library>     # optional; the file name is used otherwise
  student: S1001                   # optional; any account from data/DEMO_LOGINS.md
  turns:
    - user: "<what the student types>"
      expect: "<text the answer must contain>"      # one text, or a list where all must appear
      never: ["<text that must not appear>"]        # optional
    - user: "<follow-up>"
      expect_any: ["<one acceptable text>", "<another>"]
```

Upper and lower case do not matter. Every conversation starts with its own login, so questions about personal records work.

- Check the files: `.venv-app/bin/python scripts/evaluate.py --check`
- Run them: `.venv-app/bin/python scripts/evaluate.py --name local` (the services must be running)

Cover follow-ups, changing topic mid-task, corrections, spelling mistakes, questions that have no answer, attempts to see
another student's records, and the hard cases in `data/DATA_NOTES.md`. For repair reports, also cover a student who
confirms before being asked, and one who answers the confirmation question with something unrelated.
Keep about 20 conversations aside (for example in a folder outside this one) and do not run them until the end.
