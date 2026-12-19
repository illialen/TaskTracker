const statusMessage = document.querySelector("#status");
const logoutButton = document.querySelector("#logout");
let accessToken;

async function finishSignIn() {
  try {
    const exchange = await fetch("/auth/google/exchange", {
      method: "POST",
      headers: {"X-OAuth-Exchange": "1"},
      cache: "no-store",
    });
    if (!exchange.ok) {
      throw new Error("Sign-in ticket is unavailable");
    }
    ({access_token: accessToken} = await exchange.json());
    const headers = {Authorization: `Bearer ${accessToken}`};
    const [profile, tasks] = await Promise.all([
      fetch("/auth/me", {headers, cache: "no-store"}),
      fetch("/tasks", {headers, cache: "no-store"}),
    ]);
    if (!profile.ok || !tasks.ok) {
      throw new Error("Authenticated requests did not complete");
    }
    const user = await profile.json();
    const visibleTasks = await tasks.json();
    document.querySelector("#account").textContent = `#${user.id} · ${user.role}`;
    document.querySelector("#profile").textContent = `HTTP ${profile.status}`;
    document.querySelector("#tasks").textContent = `HTTP ${tasks.status}, доступних задач: ${visibleTasks.length}`;
    document.querySelector("#result").hidden = false;
    logoutButton.hidden = false;
    statusMessage.textContent = "TaskTracker підтвердив вхід і доступ до захищених маршрутів.";
  } catch {
    statusMessage.textContent = "Не вдалося завершити вхід. Запусти нову спробу.";
  }
}

logoutButton.addEventListener("click", async () => {
  try {
    const response = await fetch("/auth/logout", {
      method: "POST",
      headers: {Authorization: `Bearer ${accessToken}`},
      cache: "no-store",
    });
    if (!response.ok) throw new Error("Logout not completed");
    accessToken = undefined;
    logoutButton.hidden = true;
    statusMessage.textContent = "Сеанс завершено.";
  } catch {
    statusMessage.textContent = "Не вдалося завершити сеанс. Спробуй ще раз.";
  }
});

finishSignIn();
