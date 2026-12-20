# TAELUM Business Management System — starter

This is the first setup stage: Flask app, responsive dashboard shell, exact approved colour palette, and MySQL connection configuration.

## 1. Requirements
- Python 3.10+
- MySQL Server 8.0
- VS Code

## 2. Create and activate a virtual environment

Windows PowerShell, from this project folder:

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## 3. Install packages

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 4. Create the MySQL database

Open MySQL Workbench or the MySQL command line and run the contents of `database.sql`.

## 5. Configure your database password

Copy `.env.example` and rename the copy to `.env`.
Enter your actual MySQL password in `DB_PASSWORD`.
Do not share or upload `.env`.

If your MySQL root account has no password, leave `DB_PASSWORD=` blank.

## 6. Run the website

```powershell
python -m flask --app app run --debug
```

Open http://127.0.0.1:5000 in your laptop browser.

To check the database connection, open:
http://127.0.0.1:5000/health

Expected result when connected:

```json
{"database":"connected","status":"ok"}
```

## Important
The dashboard currently uses zero/sample placeholder values. The next stages add real MySQL tables, authentication, purchase/sales forms, inventory calculations, profit/loss, and PDF exports. Do not treat the placeholder chart as actual business data.
