# whatsthedamage

This tool is designed to categorize your bank transactions and generate insightful reports. It relies on your bank's export functionality to save your historical data into CSV format.

_The slang phrase "what's the damage?" is often used to ask about the cost or price of something, typically in a casual or informal context. The phrase is commonly used in social settings, especially when discussing expenses or the results of an event._

`whatsthedamage` provides **three interfaces** for different use cases:

1. **Command-Line Interface (CLI)** - For local, interactive use, mostly for troubleshooting.
2. **Web Interface (SPA)** - For users who prefer browser-based UI, this provides the most features.
3. **REST API** - The OpenAPI 3.0.3 specification at `/api/v2/openapi.json` is the complete endpoint reference; see [docs/api-first-architecture.md](docs/api-first-architecture.md) for the architecture and development conventions.

## Main Features
 - User accounts to persist your transactions bound to your user. Each user only sees their own data.
 - Process CSV exports. Supports multi-account and multi-currency. Imported transactions are stored per user.
 - Categorizes transactions into well known [accounting categories](#transaction-categories).
 - Categorizes transactions into custom categories by using regular expressions or a [machine learning model](#machine-learning-categorization).
 - Correct merchant, category, and notice inline on the Transactions and category month transactions pages; corrections are persisted on the server bound to your account. Merchant and category corrections can be applied to future imports automatically, or kept to a single transaction. See [Transaction corrections](#transaction-corrections).
 - Data retention and account deletion: personal data is deleted 6 months after your last login or upon request, with a 7-day grace period. See [Data retention](#data-retention-and-account-deletion).
 - Transactions can be pre-filtered by start and end dates. Both dates must be provided for date filtering; supplying only one of them falls back to month-based grouping. If no filter is set, grouping is based on the number of months.
 - Statistical algorithms to highlight outlier categories or transactions. (Web interface only)
 - Visualize reports using Bar charts, Pie charts, etc. (Web interface only)
 - Pivot table to set up your own reports. (Web interface only)

## Tested Bank providers
- K&H Bank Zrt.

## Transaction categories

This is the list of transaction categories `whatsthedamage` uses by default.

- **Balance** (calculated): Your total balance per time period. Basically the sum of all deposits minus the sum of all your purchases.
- **Clothes**: Clothing related purchases.
- **Cost of Living:** (calculated): The summary of Grocery, Loan, Transportation, Utility, Payment, Fee and Health categories. See: [COST_OF_LIVING_CATEGORY_IDS](src/whatsthedamage/config/config.py)
- **Deposit**: Money added to the account, such as direct deposits from employers, cash deposits, or transfers from other accounts.
- **Dining Out**: Restaurants, takeaway food, etc.
- **Electronics and Digital Services**: Purchases of electronics, software, digital subscriptions, streaming services, etc.
- **Entertainment and Leisure**: Spending related to entertainment, leisure activities, sports, recreation, massage, going to a bar or cinema.
- **Fee**: Charges applied by the bank, such as monthly maintenance fees, overdraft fees, or ATM fees.
- **Grocery**: Everything considered to sustain your life. Mostly food and other basic things required by your household.
- **Health**: Medicines, visiting a doctor, etc.
- **Home Maintenance**: Spendings on your housing, maintenance, reconstruction, etc.
- **Insurance**: Insurance premiums for health, vehicle, property, etc.
- **Interest**: Earnings on the account balance, typically seen in savings accounts or interest-bearing checking accounts.
- **Loan**: Any type of loans, mortgage.
- **Other**: Any transactions which do not fit into any of the other categories.
- **Payment**: Scheduled payments for bills or loans, which can be set up as automatic payments.
- **Refund**: Money returned to the account, often from returned purchases or corrections of previous transactions.
- **Total Spendings** (calculated): The sum of all spending transactions in a given period.
- **Transfer**: Movements of money between accounts, either within the same bank or to different banks.
- **Transportation**: Public transport, taxi, fuel, parking, tolls, etc.
- **Utility**: Regular, monthly recurring payments for stuff like Rent, Electricity, Gas, Water, Phone bills, etc.
- **Withdrawal**: Money taken out of the account, including ATM withdrawals, cash withdrawals at the bank, and electronic transfers.

Custom categories can be user-defined via config. Feel free to add your own categories into config.yml.

Note: the Machine Learning model was trained on the categories listed above.

## Privacy

My financial details are considered a private matter between myself and my chosen bank. To process my bank account exports, I need a solution that ensures only I have access to the data.

- Support for Open Banking (PSD2) is out of the scope.
- Your data stays on your infrastructure. Imported transactions, user accounts, and sessions are stored in a local database (SQLite by default, file `app.db`). There is no telemetry, no external service, and no data leaves the server it runs on. Back up or delete the database file to manage your data.
- Each account only has access to its own transactions. User management is local: passwords are hashed with Argon2, sessions are database-backed, and sensitive endpoints are rate limited. All API endpoints require an authenticated session except public reference data (category definitions, CSV profiles, the API schema) and the authentication endpoints (register, register confirmation, login, password reset, CSRF token), every response carries security headers (CSP, HSTS, frame and sniffing protection), and allowed CORS origins are configurable via the `WHATSTHEDAMAGE_CORS_ORIGINS` environment variable.
- Previous versions kept processed results only in a short-lived cache. Transactions are now persisted so you can browse, correct, and re-analyze your full history without re-uploading the CSV every time.
- Machine Learning models can be built to help reducing the burden of writing regular expressions to categorize your transactions. Your data, your model.

## Install

This chapter describes how to install `whatsthedamage` in production. The pre-built Docker image is the recommended install path; installing from source is the alternative. For development purposes check out the [Development](#development) chapter.

**Note**: The CLI tool works independently without the frontend or a database. The web interface and REST API require user accounts and a database: it uses SQLite by default (file `app.db`, created automatically on first start) and can be pointed at any SQLAlchemy-supported database (e.g., PostgreSQL) via the `WHATSTHEDAMAGE_DATABASE_URI` environment variable. For web interface usage, see also [frontend/README.md](frontend/README.md) for additional requirements (Node.js 24+, npm 10+). Back up the database file in production; it contains your users and transactions.

### Install from source

Requires Python 3.11+ and the `file` system package (libmagic) used for MIME type detection.

Clone the repository and install the package with pip — into a virtual environment, since pip refuses system-wide installs on recent distributions:

```shell
$ git clone https://github.com/abalage/whatsthedamage.git
$ cd whatsthedamage
$ python3 -m venv .venv
$ source .venv/bin/activate
$ pip install .
```

To serve the web interface from a source install, build the frontend and copy its build output to `src/whatsthedamage/view/static/dist/` (see [frontend/README.md](frontend/README.md) and [docs/frontend-architecture.md](docs/frontend-architecture.md)); the CLI and the REST API work without it.

The web interface requires you to start a WSGI server (e.g. gunicorn) manually.

Gunicorn requires either a configuration file or proper command line arguments passed when invoked from command line.

The repository contains an example [gunicorn_conf.py](config/gunicorn_conf.py) you can use out of the box.

```shell
$ gunicorn --config config/gunicorn_conf.py whatsthedamage.app:app
```

Issue the command from the repository root: `config/gunicorn_conf.py` is not part of the installed package.

**Required environment variable**: serving under gunicorn fails at startup unless `WHATSTHEDAMAGE_SECRET_KEY` is set to a stable, non-empty secret (e.g. the output of `python3 -c 'import secrets; print(secrets.token_hex(32))'`). Without it every worker would sign sessions with its own random key, invalidating all sessions on each restart, so the application refuses to boot instead. Single-process development servers are unaffected and keep the automatic fallback.

**Reverse proxy deployments**: the `X-Forwarded-For` header is ignored by default — any client can forge it, and this address keys the rate-limit buckets and the auth audit logs. If the application runs behind a trusted reverse proxy, set `WHATSTHEDAMAGE_TRUSTED_PROXY=true` (enabled only by the exact value `true`, case-insensitive; `1`/`yes`/`on` do not enable it) to take the client IP from the rightmost `X-Forwarded-For` entry, written by your proxy. Upgrade note: deployments that previously relied on the header being honored unconditionally now key rate limiting and audit logs on the proxy address until the flag is set.

### Docker image

You can use the pre-built Docker image to run the software in production.

The same `WHATSTHEDAMAGE_SECRET_KEY` requirement applies: without it the container fails at startup. Use a stable secret in production so sessions survive restarts.

```shell
$ docker run --rm -ti --publish 5000:5000/tcp -e WHATSTHEDAMAGE_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))') ghcr.io/abalage/whatsthedamage:latest
```

You can access the web interface on [http://localhost:5000](http://localhost:5000). Register a user account on first use.

Note: the database is stored inside the container by default. Mount a volume for the database file (or set `WHATSTHEDAMAGE_DATABASE_URI` to an external database) if you want your users and transactions to survive container recreation.

### Scheduling the retention purge

Neither data retention trigger (inactivity, account deletion) runs automatically; both are executed by a Flask CLI command:

```shell
$ flask --app whatsthedamage.app retention-purge
```

The command permanently deletes accounts whose deletion grace period has elapsed and the accounts of users inactive for longer than the retention window (see [Data retention and account deletion](#data-retention-and-account-deletion) and [docs/retention-policy.md](docs/retention-policy.md)). Schedule it periodically, e.g. daily via cron:

```cron
0 3 * * * cd /path/to/whatsthedamage && flask --app whatsthedamage.app retention-purge
```

In containerized deployments run the command inside the container, e.g. `docker exec <container> flask --app whatsthedamage.app retention-purge`. It is idempotent and safe to run while the application is serving requests.

## CLI Usage

The CLI interface provides `--help` to show you the available options. For start you can simply provide a path to your CSV export.

```bash
whatsthedamage /path/to/transactions.csv
```

## Advanced usage

### CSV profiles

To properly read a bank provider's CSV format `CSV profiles` are used. A CSV profile (`CsvProfile`) provides settings to parse the CSV format as well as a mapping to match parsed CSV fields to attributes the software expects.

The list of available CSV profiles and their format is stored in [csv_profiles](src/whatsthedamage/config/csv_profiles.py).

### Configuration File

Providing custom categories and regular expressions can be done by creating a custom configuration file.

A default configuration in YAML format is provided as [config.yml.default](src/whatsthedamage/config/config.yml.default). You can use this as a base to extend it. This is the format of the configuration file.

The field `enricher_pattern_sets` are used for matching transactions defined in `partner` and `type` fields to categories.

The field `text_cleaning` provides regular expressions to strip off information from `partner` attribute values not required for categorization like `company_suffixes` or fixing mispelled or buggy texts with `buggy_partner_replacements`. 

Warning: Only use these if you know what you are doing.

```
enricher_pattern_sets:
  partner:
    grocery:
      - "abc.*"
  ...

  type:
    loan:
      - "hitel.*"
      - "késedelmi.*"
    withdrawal:
      - "Készpénzfelvét.*"
  ...

text_cleaning:
  company_suffixes:
    - "\\s+(?:[Kk]ft|[Zz]rt|[Rr]t|[Nn]yrt)\\.*\\b"
    - "\\s*(es\\s+)?tarsasag\\s*$"
    - "\\s*korlatolt\\s+felelossegu\\s*$"
    - "\\s*kisker\\s*$"
    - "\\s*szolgaltato\\s*$"
    - "\\s*kereskedelmi\\s*$"
    ...
  buggy_partner_replacements:
    "CUKRA SZDA": "Cukrászda"
    "vende glo": "Vendeglő"
```

Note: Currently adding a new category also requires adding them to `AVAILABLE_CATEGORIES` in [config.py](src/whatsthedamage/config/config.py).

### Machine Learning categorization

Writing regular expressions might be easy for IT professionals, but it is definitely hard or even impossible for others. Maintaining them can also be challenging, even for professionals.

Using a machine learning model can automatically learn patterns from a given transaction history, making categorization faster and probably more accurate without manual rule creation.

This project does not provide any pre-built model on purpose because of the risk of model inversion. Model inversion may reveal transaction data used for training the model to possible third parties which would defeat the purpose of the tool.  

However you can create your own model for categorization, just follow the steps in [README_ML.md](README_ML.md) file.

### Transaction corrections

Web interface and REST API only.

The automatic categorization will not be perfect. On the Transactions and category month transactions pages you can correct the merchant, category, and notice of any transaction by clicking the cell. Corrections are stored on the server, bound to your account, and survive re-uploads.

A correction is either a **merchant rule** or a **per-transaction exception**, depending on the field and your choice:

| Field | Default behavior | Can be limited to this transaction? |
|---|---|---|
| Merchant | Becomes a merchant rule, applied to future imports of the same merchant | Yes, uncheck "Apply to future" |
| Category | Becomes a merchant rule, applied to future imports of the same merchant | Yes, uncheck "Apply to future" |
| Notice | Always applies to this transaction only | Notices are per-transaction by nature |

When you edit the merchant or category of a transaction, an **Apply to future** checkbox is shown (checked by default). Leave it checked to create or update the merchant rule; uncheck it to correct only this one transaction, for example when a single purchase from a known merchant belongs somewhere else. Rules are looked up by the original (CSV) partner name using a case-insensitive exact match, so a rule for `FOOBAR MARKET KFT` also matches `foobar market kft`.

Details worth knowing:

- Rules apply to future imports only. Correcting a merchant rule later never rewrites transactions that are already stored; an exception you made on one transaction also stays intact when a rule for the same merchant is created afterwards.
- Notice corrections never become rules. Writing "birthday gift" on one transaction will not stamp that notice on every future transaction of the merchant.
- The pre-correction category and notice of each transaction are preserved (returned as `original_category_id` and `original_notice` by the API), so the original values remain available.
- Re-importing a CSV never duplicates transactions and never overwrites your corrections: the deduplication key (`date + type + original partner + amount + currency + account`) is computed from the original row and is immutable.
- Your rules can be listed, edited, and deleted via the REST API at `/api/v2/corrections` (see the OpenAPI specification at `/api/v2/openapi.json`).

### Data retention and account deletion

Personal data is not kept longer than necessary; the full policy is published in [docs/retention-policy.md](docs/retention-policy.md).

- **Inactivity**: the account is permanently deleted together with its transactions, corrections, and processing results 6 months after your last login (configurable via `WHATSTHEDAMAGE_RETENTION_INACTIVITY_DAYS`, default 180). A returning user must register a new account.
- **Account deletion**: request deletion in the Settings (API: `DELETE /api/v2/auth/account`, requires your current password). All sessions are revoked immediately and the account is permanently deleted after a 7-day grace period (configurable via `WHATSTHEDAMAGE_ACCOUNT_DELETION_GRACE_DAYS`, default 7). Logging in before the deadline cancels the deletion.
- **Shared corrections**: anonymized corrections you opted in to share (merchant names and categories only) are retained permanently. When you request account deletion you can choose to withdraw the shared corrections you contributed; the withdrawal removes your contributions together with your account (default off, see [docs/retention-policy.md](docs/retention-policy.md)).

The purge does not run automatically; it is executed by a Flask CLI command that must be scheduled periodically (e.g. daily via cron):

```bash
flask --app whatsthedamage.app retention-purge
```

See [Running the retention job](docs/retention-policy.md#running-the-retention-job) in the retention policy for details, including running it in a container.

### Troubleshooting

CLI usage only.

To troubleshoot why a transaction was assigned to a particular category, enable verbose mode using the `-v` or `--verbose` command line option.  

Should you want to check your regular expressions then you can use a handy online tool like https://regex101.com/.

Note: Regexp values are not stored as raw strings, so watch out for possible backslashes. For more information, see [What exactly is a raw string regex and how can you use it?](https://stackoverflow.com/questions/12871066/what-exactly-is-a-raw-string-regex-and-how-can-you-use-it).

## Limitations

- The categorization process may fail to categorize transactions because of the quality of the regular expressions / ML model. The transaction might be categorized as 'other'.
- The tool assumes that an account only uses a single currency.
- Password reset relies on the one-time recovery code shown at registration; there is no email-based account recovery.

## Development

1. Clone the project repository: `git clone https://github.com/abalage/whatsthedamage.git`
2. Change directory containing the clone.
3. Issue `make dev`
4. Check [ARCHITECTURE.md](ARCHITECTURE.md) to get onboard.

The repository comes with a Makefile using 'GNU make' to automatize recurring actions. Issue `make help` to see the usage.

### Localization

The application frontend by default uses the English language, however it also supports Hungarian language.

For translation support [vue3-gettext](https://github.com/jshmrtn/vue3-gettext) is used.

1. To update the English .pot file with new translatable strings use `make lang` (requires the development environment, see [Development](#development)).
```shell
$ make lang
```
2. Create or edit the .po file to add translations by a tool like `poedit` (e.g. `frontend/src/locales/hu.po` for Hungarian).
```shell
$ poedit frontend/src/locales/hu.po
```
3. Compile the .po files into the `translations.json` file the frontend loads:
```shell
$ cd frontend && npm run gettext-compile
```

### Contributing

Contributions are welcome! If you have ideas for improvements, bug fixes, new features, or additional documentation, feel free to open an issue or submit a pull request.

To contribute:

1. **Fork the repository** and create your branch from `main`.
2. **Make your changes** with clear commit messages.
3. **Test your changes** to ensure nothing is broken.
4. **Open a pull request** describing your changes and the motivation behind them.

If you have questions or need help getting started, open an issue and we'll be happy to assist.

Thank you for helping make this project better!
