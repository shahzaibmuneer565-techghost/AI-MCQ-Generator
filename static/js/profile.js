
"use strict";

// ==========================================
// 1. GET HTML ELEMENTS
// ==========================================

const profileForm = document.getElementById("profileForm");
const passwordForm = document.getElementById("passwordForm");

const profileMessage = document.getElementById("profileMessage");
const passwordMessage = document.getElementById("passwordMessage");

const saveProfileBtn = document.getElementById("saveProfileBtn");
const changePasswordBtn = document.getElementById("changePasswordBtn");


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
            "Security token is missing. Refresh the page and try again."
        );

    }

    return token;

}


// ==========================================
// 3. API RESPONSE HANDLING
// ==========================================

async function parseApiResponse(response, actionName) {

    const responseText = await response.text();

    let data;

    try {

        data = responseText
            ? JSON.parse(responseText)
            : {};

    } catch (error) {

        console.error(
            `${actionName} returned a non-JSON response:`,
            responseText
        );

        throw new Error(
            `${actionName} failed. The server returned an HTML response ` +
            `(HTTP ${response.status}). Check the Flask terminal for details.`
        );

    }

    if (!response.ok || !data.success) {

        throw new Error(
            data.error || `${actionName} failed. Please try again.`
        );

    }

    return data;

}


// ==========================================
// 4. DISPLAY MESSAGES
// ==========================================

function displayMessage(element, text, success = false) {

    if (!element) {
        return;
    }

    element.textContent = text;

    element.className = success
        ? "message success"
        : "message error";

}


// ==========================================
// 5. LOAD STUDENT PROFILE
// ==========================================

async function loadProfile() {

    try {

        const response = await fetch("/api/me", {

            method: "GET",

            credentials: "same-origin",

            cache: "no-store"

        });


        const data = await parseApiResponse(
            response,
            "Loading profile"
        );


        if (!data.authenticated || !data.user) {

            window.location.replace("/");

            return;

        }


        const user = data.user;

        const displayUsername = document.getElementById(
            "displayUsername"
        );

        const displayEmail = document.getElementById(
            "displayEmail"
        );

        const displayCreatedAt = document.getElementById(
            "displayCreatedAt"
        );

        const profileUsername = document.getElementById(
            "profileUsername"
        );

        const profileEmail = document.getElementById(
            "profileEmail"
        );


        if (displayUsername) {
            displayUsername.textContent = user.username;
        }

        if (displayEmail) {
            displayEmail.textContent = user.email;
        }

        if (displayCreatedAt) {
            displayCreatedAt.textContent =
                user.created_at || "Not available";
        }

        if (profileUsername) {
            profileUsername.value = user.username;
        }

        if (profileEmail) {
            profileEmail.value = user.email;
        }

    } catch (error) {

        displayMessage(
            profileMessage,
            error.message || "Unable to load your profile."
        );

        console.error(
            "Profile loading error:",
            error
        );

    }

}


// ==========================================
// 6. UPDATE PROFILE
// ==========================================

if (profileForm) {

    profileForm.addEventListener("submit", async function(event) {

        event.preventDefault();

        if (saveProfileBtn) {

            saveProfileBtn.disabled = true;

            saveProfileBtn.textContent = "Saving...";

        }


        try {

            const csrfToken = getCsrfToken();

            const response = await fetch("/api/profile", {

                method: "PUT",

                headers: {

                    "Content-Type": "application/json",

                    "X-CSRF-Token": csrfToken

                },

                credentials: "same-origin",

                body: JSON.stringify({

                    username: document.getElementById(
                        "profileUsername"
                    ).value.trim(),

                    email: document.getElementById(
                        "profileEmail"
                    ).value.trim()

                })

            });


            const data = await parseApiResponse(
                response,
                "Profile update"
            );


            displayMessage(
                profileMessage,
                data.message || "Profile updated successfully.",
                true
            );


            await loadProfile();

        } catch (error) {

            displayMessage(
                profileMessage,
                error.message || "Profile update failed."
            );

            console.error(
                "Profile update error:",
                error
            );

        } finally {

            if (saveProfileBtn) {

                saveProfileBtn.disabled = false;

                saveProfileBtn.textContent = "Save Profile";

            }

        }

    });

}


// ==========================================
// 7. CHANGE PASSWORD
// ==========================================

if (passwordForm) {

    passwordForm.addEventListener("submit", async function(event) {

        event.preventDefault();


        const currentPassword = document.getElementById(
            "currentPassword"
        ).value;

        const newPassword = document.getElementById(
            "newPassword"
        ).value;

        const confirmPassword = document.getElementById(
            "confirmPassword"
        ).value;


        if (!currentPassword) {

            displayMessage(
                passwordMessage,
                "Enter your current password."
            );

            return;

        }


        if (newPassword !== confirmPassword) {

            displayMessage(
                passwordMessage,
                "New password and confirmation do not match."
            );

            return;

        }


        if (newPassword.length < 8 || newPassword.length > 128) {

            displayMessage(
                passwordMessage,
                "New password must be 8-128 characters long."
            );

            return;

        }


        if (changePasswordBtn) {

            changePasswordBtn.disabled = true;

            changePasswordBtn.textContent = "Updating...";

        }


        try {

            const csrfToken = getCsrfToken();

            const response = await fetch("/api/change-password", {

                method: "POST",

                headers: {

                    "Content-Type": "application/json",

                    "X-CSRF-Token": csrfToken

                },

                credentials: "same-origin",

                body: JSON.stringify({

                    current_password: currentPassword,

                    new_password: newPassword

                })

            });


            const data = await parseApiResponse(
                response,
                "Password change"
            );


            displayMessage(
                passwordMessage,
                data.message || "Password changed successfully.",
                true
            );


            passwordForm.reset();


        } catch (error) {

            displayMessage(
                passwordMessage,
                error.message || "Password update failed."
            );

            console.error(
                "Password change error:",
                error
            );

        } finally {

            if (changePasswordBtn) {

                changePasswordBtn.disabled = false;

                changePasswordBtn.textContent = "Change Password";

            }

        }

    });

}


// ==========================================
// 8. INITIALIZE PROFILE
// ==========================================

loadProfile();

console.log(
    "Student profile management loaded with CSRF protection."
);
