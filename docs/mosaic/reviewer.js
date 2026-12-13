"use strict";

const form = document.getElementById("login");
const errorMessage = document.getElementById("login-error");
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch("/api/login", {
      method: "POST",
      credentials: "same-origin",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        username: document.getElementById("username").value,
        password: document.getElementById("password").value
      })
    });
    if (!response.ok) {
      errorMessage.textContent = "Check your reviewer credentials and try again.";
      return;
    }
    window.location.assign("/mosaic/");
  } catch {
    errorMessage.textContent = "The reviewer service is unavailable.";
  } finally {
    button.disabled = false;
  }
});
