from fastapi import FastAPI, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import sqlite3
import uuid

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# Создание БД
conn = sqlite3.connect("exchange.db", check_same_thread=False)
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    username TEXT,
    balance INTEGER DEFAULT 0
)
""")
cursor.execute("""
CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    title TEXT,
    description TEXT,
    price INTEGER,
    author_id TEXT,
    executor_id TEXT,
    status TEXT DEFAULT 'open'
)
""")
conn.commit()

def get_user(user_id):
    cursor.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    user = cursor.fetchone()
    if not user:
        cursor.execute("INSERT INTO users (user_id, username, balance) VALUES (?, ?, ?)",
                       (user_id, f"User_{user_id[:4]}", 10))
        conn.commit()
        cursor.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        user = cursor.fetchone()
    return {"user_id": user[0], "username": user[1], "balance": user[2]}

@app.get("/", response_class=HTMLResponse)
def home(request: Request, user_id: str = None):
    if not user_id:
        user_id = str(uuid.uuid4())[:8]
        return RedirectResponse(url=f"/?user_id={user_id}")
    
    user = get_user(user_id)
    cursor.execute("SELECT * FROM tasks WHERE status='open'")
    open_tasks = cursor.fetchall()
    cursor.execute("SELECT * FROM tasks WHERE executor_id=? AND status='in_work'", (user_id,))
    my_tasks = cursor.fetchall()
    
    return templates.TemplateResponse("index.html", {
        "request": request,
        "user": user,
        "open_tasks": open_tasks,
        "my_tasks": my_tasks,
        "user_id": user_id
    })

@app.post("/create_task")
def create_task(user_id: str = Form(...), title: str = Form(...), description: str = Form(...), price: int = Form(...)):
    user = get_user(user_id)
    if user["balance"] < price:
        raise HTTPException(400, "Не хватает денег")
    if price < 2:
        raise HTTPException(400, "Минимальная цена 2 рубля")
    
    task_id = str(uuid.uuid4())[:8]
    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id=?", (price, user_id))
    cursor.execute("INSERT INTO tasks (task_id, title, description, price, author_id, status) VALUES (?,?,?,?,?,?)",
                   (task_id, title, description, price, user_id, "open"))
    conn.commit()
    return RedirectResponse(url=f"/?user_id={user_id}", status_code=303)

@app.post("/take_task/{task_id}")
def take_task(task_id: str, user_id: str = Form(...)):
    cursor.execute("SELECT * FROM tasks WHERE task_id=? AND status='open'", (task_id,))
    task = cursor.fetchone()
    if not task:
        raise HTTPException(400, "Задание уже взято")
    
    cursor.execute("UPDATE tasks SET executor_id=?, status='in_work' WHERE task_id=?", (user_id, task_id))
    conn.commit()
    return RedirectResponse(url=f"/?user_id={user_id}", status_code=303)

@app.post("/complete_task/{task_id}")
def complete_task(task_id: str, user_id: str = Form(...)):
    cursor.execute("SELECT * FROM tasks WHERE task_id=? AND executor_id=? AND status='in_work'", (task_id, user_id))
    task = cursor.fetchone()
    if not task:
        raise HTTPException(400, "Задание не найдено")
    
    price = task[3]
    author_id = task[4]
    executor_id = task[5]
    commission = price // 2
    
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (price - commission, author_id))
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (commission, executor_id))
    cursor.execute("UPDATE tasks SET status='completed' WHERE task_id=?", (task_id,))
    conn.commit()
    return RedirectResponse(url=f"/?user_id={user_id}", status_code=303)