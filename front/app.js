const login = document.querySelector("#login");
const board = document.querySelector("#board");
const create = document.querySelector("#create");
const list = document.querySelector("#tasks");
const message = document.querySelector("#status");
let authorization;

async function request(path = "", method = "GET", data) {
  const response = await fetch("/api/tasks" + path, {
    method,
    headers: { Authorization: authorization, "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  if (response.status === 429) throw new Error("Лимит запросов. Повторите через минуту.");
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.error || "Запрос отклонён (" + response.status + ")");
  }
  return response;
}

function action(button, handler) {
  button.onclick = async () => {
    message.textContent = "";
    button.disabled = true;
    try {
      await handler();
    } catch (error) {
      message.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  };
}

function showTask(task) {
  const item = document.createElement("li");
  const title = document.createElement("span");
  title.textContent = task.title;
  if (task.done) title.className = "done";
  item.append(title);

  if (!create.hidden) {
    if (!task.done) {
      const finish = document.createElement("button");
      finish.textContent = "Завершить";
      action(finish, async () => {
        await request("/" + task.id + "/complete", "POST");
        finish.replaceWith("В очереди");
        message.textContent = "Команда принята. Обновите список через несколько секунд.";
      });
      item.append(finish);
    }
    const remove = document.createElement("button");
    remove.textContent = "Удалить";
    remove.className = "remove";
    action(remove, async () => {
      await request("/" + task.id, "DELETE");
      item.remove();
    });
    item.append(remove);
  }
  list.append(item);
}

async function refresh() {
  const response = await request();
  const tasks = await response.json();
  create.hidden = response.headers.get("X-Role") !== "editor";
  list.replaceChildren();
  tasks.forEach(showTask);
  message.textContent = tasks.length ? "" : "Пока нет задач";
}

login.onsubmit = async event => {
  event.preventDefault();
  const fields = new FormData(login);
  const credentials = fields.get("login") + ":" + fields.get("password");
  authorization = "Basic " + btoa(String.fromCharCode(...new TextEncoder().encode(credentials)));
  try {
    await refresh();
    document.querySelector("#account").textContent = fields.get("login");
    login.reset();
    login.hidden = true;
    board.hidden = false;
  } catch (error) {
    message.textContent = error.message;
  }
};

create.onsubmit = async event => {
  event.preventDefault();
  const title = new FormData(create).get("title");
  try {
    const response = await request("", "POST", { title });
    showTask(await response.json());
    message.textContent = "";
    create.reset();
  } catch (error) {
    message.textContent = error.message;
  }
};

action(document.querySelector("#refresh"), refresh);
document.querySelector("#logout").onclick = () => {
  authorization = undefined;
  board.hidden = true;
  create.reset();
  list.replaceChildren();
  message.textContent = "";
  document.querySelector("#account").textContent = "";
  login.hidden = false;
};
