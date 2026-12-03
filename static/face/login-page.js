/* Login page with face sign-in on: a device registered for the remembered
   account signs in by looking at the camera; otherwise the password comes
   first and the face is checked right after it. */
import { FaceScanner, deviceFor } from "./scan.js";

const box = document.querySelector("[data-face-login]");
const card = document.querySelector("[data-bank-login]");
const form = card?.querySelector("form.auth-form");

async function init() {
  const user = card?.dataset.bankUser;
  if (!box || !form || !user) return;
  const device = await deviceFor(user);
  if (!device) return;
  const root = box.querySelector("[data-face-scan]");
  root.dataset.faceUsername = user;
  const scanner = new FaceScanner(root);
  const usePassword = () => {
    box.hidden = true;
    form.hidden = false;
    card.classList.remove("face-login-on");
    document.getElementById("id_password")?.focus();
  };
  box.querySelector("[data-face-use-password]")?.addEventListener("click", usePassword);
  root.addEventListener("face-failed", (event) => {
    if (event.detail?.status === 403 && /chưa đăng ký/.test(event.detail.message || "")) usePassword();
  });
  document.addEventListener("dhd-login-other", usePassword);
  form.hidden = true;
  box.hidden = false;
  card.classList.add("face-login-on");
  const hadError = Boolean(document.querySelector(".auth-error"));
  if (!hadError) scanner.start();
}

init();
