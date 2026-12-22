import { login } from "./api.js";

const form = document.querySelector("#login-form");
const button = document.querySelector("#login-button");
const buttonText = document.querySelector(".button-text");
const errorMessage = document.querySelector("#login-error");

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    errorMessage.textContent = "";
    button.disabled = true;
    buttonText.textContent = "Signing in...";

    const username = document.querySelector("#username").value.trim();
    const password = document.querySelector("#password").value;

    try {
        await login(username, password);

        form.innerHTML = `
            <div class="success-state">
                <div class="brand-mark">✓</div>
                <h3>Authentication successful</h3>
                <p>Your session has been established. The workspace interface is our next build step.</p>
            </div>
        `;

        document.querySelector(".login-heading h2").textContent = "You're signed in";
        document.querySelector(".login-heading p").textContent =
            "Your Wingmate account has been authenticated.";

    } catch (error) {
        errorMessage.textContent = error.message;
        button.disabled = false;
        buttonText.textContent = "Sign in";
    }
});
