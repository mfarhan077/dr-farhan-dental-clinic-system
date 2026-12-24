# Contributing

Thanks for your interest in the Dr. Farhan Dental Clinic WhatsApp appointment system.

## Getting started

1. Fork the repository and clone your fork.
2. Install dependencies: `pip install -r requirements.txt`
3. Run the test suite before and after your change: `python -m pytest test_app.py -q`
4. Try the demo locally — see "Test it locally in real time" in the README.

## Making changes

- Keep changes focused: one fix or feature per pull request.
- Booking, reminder, and owner-report behaviour is covered by `test_app.py`.
  If you change that behaviour, update or add tests.
- Patient-facing messages should stay natural and conversational, in the
  patient's own language where supported — never scripted number menus.
- Never commit real clinic or patient data, phone numbers, or API tokens.
  Use `.env.example` for configuration examples.

## Reporting issues

Use the issue templates for bug reports and feature requests. Include the
exact message sequence that triggered the problem, what you expected, and
what actually happened.
