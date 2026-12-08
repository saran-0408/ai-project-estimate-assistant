# AI Project Estimation Assistant

A full-stack Flask web app that estimates software projects with the **COCOMO model** and a
**Machine Learning regression model**. It predicts effort (person-months), duration, cost, team
size, resources and risks, saves everything to **SQLite** and exports **PDF / Excel** reports.

---

## Features

| Module | What it does |
|---|---|
| Dashboard | Total projects, average cost, average duration, total effort, recent estimations, COCOMO vs ML chart, risk distribution |
| Project input | Name, KLOC, complexity, type, team experience, developer count, hourly rate, tech stack, hours/month, extra expenses, contingency, start date, COCOMO mode, estimation basis. Live preview while typing, plus a "Fill sample data" button |
| COCOMO | Basic and Intermediate COCOMO 81 (organic / semi-detached / embedded, auto-detected or chosen). EAF from the CPLX and AEXP cost drivers |
| Machine learning | scikit-learn Linear Regression in log space, 80/20 train/test split, 5-fold CV, metrics R², MAE, RMSE, MMRE, MdMRE, PRED(25), compared with COCOMO on the same test set |
| Cost | Total = Effort × (hourly rate × hours/month) + expenses + contingency |
| Timeline | Nominal COCOMO schedule, schedule with your team, start and end dates, 5 milestones, Gantt chart |
| Resources | Developers, PM, tech lead, QA, UI/UX, DevOps, data and hardware roles, technical resources |
| Bonus | 90% prediction interval, risk scoring with mitigations, historical comparison, PDF and Excel export |
| Data | Users (with login), projects, estimations, cost, timeline, milestones, change history. View, update and delete |

## About the ML data (please read)

The training data in `model/data/projects_dataset.csv` is **synthetic**. `model/train_model.py`
generates 600 projects from COCOMO-style equations with invented project-type, technology and
team-overhead factors plus random noise. Each row is marked `is_synthetic = 1`.

All accuracy figures in the app are real calculations on a held-out test set, **but they show
how well the model fits this synthetic data, not real-world accuracy.** The app labels this
everywhere the metrics appear.

To use real data, create a CSV with these columns:

```
kloc, developer_count, complexity, project_type, team_experience, tech_stack, effort_pm
```

Allowed category values are in `model/options.py`. Leave out the `is_synthetic` column. Then run:

```bash
python model/train_model.py --csv path/to/your_projects.csv
```

The app will then label the model as trained on user-supplied data.

The 90% prediction interval comes from the spread of the test-set residuals in log space. It is
shown only when the inputs fall inside the training data range. Outside that range the app says
the ML value is an extrapolation.

---

## Installation

Requirements: **Python 3.10 or newer**, plus an internet connection in the browser (Bootstrap,
Bootstrap Icons, Chart.js and the font load from CDNs).

```bash
cd AI-Project-Estimation-Assistant
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
python app.py
```

Open **http://127.0.0.1:5000** and log in with the demo account:

- Username: **demo**
- Password: **demo123**

The demo account comes with 8 fictional sample projects. You can also register your own account,
and choose INR, USD, EUR or GBP as its currency.

On first start the app creates the database tables, trains the ML model if
`model/saved/effort_model.joblib` does not exist yet (this takes about a second), and seeds the
demo account.

## Running in VS Code

1. **File → Open Folder…** and select `AI-Project-Estimation-Assistant`.
2. Install the **Python** extension (Microsoft) if you don't have it.
3. Open a terminal with **Terminal → New Terminal** and create the virtual environment:
   `python -m venv venv`
4. Press **Ctrl+Shift+P**, run **Python: Select Interpreter**, and pick the `venv` interpreter.
5. In the terminal, activate the venv (see above) and run `pip install -r requirements.txt`.
6. Open `app.py` and click **Run Python File** (▶ in the top-right corner), or run `python app.py`.
7. **Ctrl+click** the `http://127.0.0.1:5000` link in the terminal.

Optional, to debug with breakpoints: open **Run and Debug**, click **create a launch.json file**,
choose **Python Debugger → Flask**, and set the app to `app.py`.

## Useful commands

| Command | Purpose |
|---|---|
| `python app.py` | Start the web app (debug mode on). Set `FLASK_DEBUG=0` to turn it off |
| `python model/train_model.py` | Retrain the model and print test metrics |
| `python model/train_model.py --csv data.csv` | Train on your own data |
| Delete `database.db` | Reset all data (it is recreated with the demo account on the next start) |

For anything beyond local use, set your own secret key with the `SECRET_KEY` environment variable.

---

## Project structure

```
AI-Project-Estimation-Assistant/
├── app.py                      Flask routes, validation, CSRF, auth
├── requirements.txt
├── database.db                 SQLite database (auto-created)
├── model/
│   ├── cocomo.py               COCOMO 81 basic + intermediate
│   ├── train_model.py          synthetic dataset, preprocessing, training, evaluation
│   ├── prediction.py           loads the model, predictions and intervals
│   ├── estimator.py            cost, timeline, resources, risk (combines COCOMO + ML)
│   ├── options.py              shared dropdown values
│   ├── data/projects_dataset.csv   (synthetic) training data
│   └── saved/                  trained model + metrics.json (auto-created)
├── database/
│   ├── db_config.py            schema and CRUD functions
│   └── sample_data.py          demo user and sample projects
├── utils/report_generator.py   PDF (ReportLab) and Excel (openpyxl) reports
├── templates/                  index, login, register, dashboard, project_input,
│                               results, history, model, error (+ base layouts)
├── static/css/style.css        purple and white theme
├── static/js/script.js         validation, live preview, charts, delete modal
├── exports/                    generated reports
└── README.md
```

## Estimation formulas

- **COCOMO effort:** `Effort = a × KLOC^b × EAF`, where EAF = CPLX × AEXP
- **COCOMO time:** `TDEV = c × Effort^d`
- **Recommended team:** `ceil(Effort / TDEV)`
- **Planned duration:** `max(Effort / your developers, 0.75 × TDEV)`. Per COCOMO, compressing a
  schedule below 75% of nominal isn't feasible.
- **Final effort:** the average of COCOMO and ML (default), or either one alone
- **Cost:** `Effort × hourly rate × hours/month + expenses + contingency %`

| Mode | a (basic) | a (intermediate) | b | c | d |
|---|---|---|---|---|---|
| Organic | 2.4 | 3.2 | 1.05 | 2.5 | 0.38 |
| Semi-detached | 3.0 | 3.0 | 1.12 | 2.5 | 0.35 |
| Embedded | 3.6 | 2.8 | 1.20 | 2.5 | 0.32 |

Classic COCOMO 81 was calibrated on 1970s–80s projects, so it often overestimates effort for
modern stacks. Treat the results as a starting point and calibrate them with your own history.

## Troubleshooting

- **The page looks unstyled or charts are missing:** the browser can't reach the CDNs. Check your
  internet connection.
- **The model fails to load after upgrading scikit-learn:** the app retrains automatically. You can
  also delete `model/saved/` and restart.
- **Port 5000 is busy:** change `port=5000` at the bottom of `app.py`.
