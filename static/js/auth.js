
"use strict";

// ==========================================
// 1. GET HTML ELEMENTS
// ==========================================

const loginForm = document.getElementById("loginForm");
const registerForm = document.getElementById("registerForm");

const loginTab = document.getElementById("loginTab");
const registerTab = document.getElementById("registerTab");

const authMessage = document.getElementById("authMessage");

const loginButton = document.getElementById("loginButton");
const registerButton = document.getElementById("registerButton");


// ==========================================
// 2. CSRF SECURITY TOKEN
// ==========================================

function getCsrfToken() {

    const tokenElement = document.querySelector(
        'meta[name="csrf-token"]'
    );

    const token = tokenElement?.getAttribute("content");

    if (!token) {

        throw new Error(
            "Security token is missing. Please refresh the page and try again."
        );

    }

    return token;

}


function getAuthHeaders() {

    return {
        "Content-Type": "application/json",
        "X-CSRF-Token": getCsrfToken()
    };

}


// ==========================================
// 3. DISPLAY MESSAGES
// ==========================================

function showAuthMessage(text, success = false) {

    if (!authMessage) {
        return;
    }

    authMessage.textContent = text;

    authMessage.classList.toggle("success", success);

}


// ==========================================
// 4. SWITCH LOGIN AND REGISTRATION
// ==========================================

if (loginTab && registerTab && loginForm && registerForm) {

    loginTab.addEventListener("click", function () {

        loginForm.classList.add("active");
        registerForm.classList.remove("active");

        loginTab.classList.add("active");
        registerTab.classList.remove("active");

        showAuthMessage("");

    });


    registerTab.addEventListener("click", function () {

        registerForm.classList.add("active");
        loginForm.classList.remove("active");

        registerTab.classList.add("active");
        loginTab.classList.remove("active");

        showAuthMessage("");

    });

}


// ==========================================
// 5. PASSWORD VISIBILITY
// ==========================================

document.querySelectorAll(".toggle-password").forEach(button => {

    button.addEventListener("click", function () {

        const target = document.getElementById(
            this.dataset.target
        );

        if (!target) {
            return;
        }

        if (target.type === "password") {

            target.type = "text";
            this.textContent = "Hide";

        } else {

            target.type = "password";
            this.textContent = "Show";

        }

    });

});


// ==========================================
// 6. LOGIN
// ==========================================

if (loginForm) {

    loginForm.addEventListener("submit", async function (event) {

        event.preventDefault();

        loginButton.disabled = true;
        loginButton.textContent = "Logging in...";

        showAuthMessage("Checking your account...");

        try {

            const response = await fetch("/api/login", {

                method: "POST",

                headers: getAuthHeaders(),

                credentials: "same-origin",

                body: JSON.stringify({

                    identifier: document.getElementById(
                        "loginIdentifier"
                    ).value.trim(),

                    password: document.getElementById(
                        "loginPassword"
                    ).value

                })

            });


            const data = await response.json().catch(() => ({}));


            if (!response.ok || !data.success) {

                throw new Error(
                    data.error || "Login failed. Please try again."
                );

            }


            showAuthMessage(
                "Login successful! Opening your dashboard...",
                true
            );


            window.location.replace("/");


        } catch (error) {

            showAuthMessage(
                error.message || "Unable to log in. Please try again."
            );

        } finally {

            loginButton.disabled = false;
            loginButton.textContent = "Login";

        }

    });

}


// ==========================================
// 7. REGISTRATION
// ==========================================

if (registerForm) {

    registerForm.addEventListener("submit", async function (event) {

        event.preventDefault();

        registerButton.disabled = true;
        registerButton.textContent = "Creating account...";

        showAuthMessage("Creating your account...");

        try {

            const response = await fetch("/api/register", {

                method: "POST",

                headers: getAuthHeaders(),

                credentials: "same-origin",

                body: JSON.stringify({

                    username: document.getElementById(
                        "registerUsername"
                    ).value.trim().toLowerCase(),

                    email: document.getElementById(
                        "registerEmail"
                    ).value.trim().toLowerCase(),

                    password: document.getElementById(
                        "registerPassword"
                    ).value

                })

            });


            const data = await response.json().catch(() => ({}));


            if (!response.ok || !data.success) {

                throw new Error(
                    data.error || "Registration failed. Please try again."
                );

            }


            showAuthMessage(
                "Account created successfully! Opening your dashboard...",
                true
            );


            window.location.replace("/");


        } catch (error) {

            showAuthMessage(
                error.message || "Unable to create your account."
            );

        } finally {

            registerButton.disabled = false;
            registerButton.textContent = "Create Account";

        }

    });

}


console.log(
    "Authentication interface loaded with CSRF protection."
);
