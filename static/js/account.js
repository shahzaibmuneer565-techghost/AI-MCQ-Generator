
"use strict";

// ==========================================
// 1. CSRF SECURITY TOKEN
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


// ==========================================
// 2. LOAD CURRENT USER PROFILE
// ==========================================

async function loadCurrentProfile() {

    try {

        const response = await fetch("/api/me", {

            method: "GET",

            credentials: "same-origin",

            cache: "no-store"

        });

        const data = await response.json().catch(() => ({}));

        if (!response.ok || !data.authenticated) {

            window.location.replace("/");

            return;

        }

        const userDisplay = document.getElementById(
            "currentUserDisplay"
        );

        if (userDisplay) {

            userDisplay.textContent =
                "Welcome, " + data.user.username;

        }

    } catch (error) {

        console.error("Profile loading error:", error);

    }

}


// ==========================================
// 3. LOGOUT
// ==========================================

const logoutButton = document.getElementById("logoutBtn");

if (logoutButton) {

    logoutButton.addEventListener("click", async function () {

        logoutButton.disabled = true;

        logoutButton.textContent = "Logging out...";

        try {

            const csrfToken = getCsrfToken();

            const response = await fetch("/api/logout", {

                method: "POST",

                headers: {

                    "X-CSRF-Token": csrfToken

                },

                credentials: "same-origin"

            });

            const data = await response.json().catch(() => ({}));

            if (!response.ok || !data.success) {

                throw new Error(
                    data.error || "Logout failed. Please try again."
                );

            }

            window.location.replace("/");

        } catch (error) {

            console.error("Logout error:", error);

            alert(error.message);

            logoutButton.disabled = false;

            logoutButton.textContent = "Logout";

        }

    });

}


// ==========================================
// 4. INITIALIZE ACCOUNT
// ==========================================

loadCurrentProfile();

console.log(
    "Account interface loaded with CSRF protection."
);
