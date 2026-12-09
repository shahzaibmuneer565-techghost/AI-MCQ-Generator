
"use strict";

// ==========================================
// 1. GET HTML ELEMENTS
// ==========================================

let currentQuizId = null;
let quizTimerInterval = null;
let quizTimeExpired = false;

const fileInput = document.getElementById("fileInput");
const dropArea = document.getElementById("dropArea");
const fileName = document.getElementById("fileName");
const filePreview = document.getElementById("filePreview");
const removeFile = document.getElementById("removeFile");

const quizForm = document.getElementById("quizForm");
const message = document.getElementById("message");
const generateBtn = document.getElementById("generateBtn");
const results = document.getElementById("results");

const allowedExtensions = ["pdf", "docx", "txt"];
const MAX_FILE_SIZE = 10 * 1024 * 1024;

if (!fileInput || !quizForm || !generateBtn || !results) {
    console.error("Required HTML elements are missing. Check index.html IDs.");
}


// ==========================================
// 2. SHARED HELPER FUNCTIONS
// ==========================================

// Read the CSRF token from the HTML meta tag.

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


// Create headers for protected requests.

function getCsrfHeaders(additionalHeaders = {}) {

    return {
        ...additionalHeaders,
        "X-CSRF-Token": getCsrfToken()
    };

}


// Display messages.

function showMessage(text, isError = false) {

    if (!message) return;

    message.textContent = text;
    message.classList.toggle("error", isError);

}


// Read JSON safely from Flask.

async function readJsonResponse(response) {

    const responseText = await response.text();

    try {

        return responseText ? JSON.parse(responseText) : {};

    } catch (error) {

        const preview = responseText.slice(0, 300).trim();

        console.error(
            "Server returned a non-JSON response:",
            response.status,
            preview
        );

        throw new Error(
            `The server returned an invalid response (HTTP ${response.status}). ` +
            (preview || "Please check the Flask terminal.")
        );

    }

}


// ==========================================
// 3. QUIZ TIMER HELPERS
// ==========================================

function stopQuizTimer() {

    if (quizTimerInterval !== null) {

        window.clearInterval(quizTimerInterval);

        quizTimerInterval = null;

    }

}


function startQuizTimer(minutes, timerElement, onExpire) {

    stopQuizTimer();

    quizTimeExpired = false;

    const durationSeconds = Math.max(
        0,
        Math.floor(Number(minutes) * 60)
    );


    // Zero means no time limit.

    if (!Number.isFinite(durationSeconds) || durationSeconds === 0) {

        timerElement.textContent = "Time limit: None";

        timerElement.classList.remove("urgent");

        return;

    }


    const deadline = Date.now() + durationSeconds * 1000;


    function updateTimer() {

        const remaining = Math.max(
            0,
            Math.ceil((deadline - Date.now()) / 1000)
        );


        const mins = Math.floor(remaining / 60);

        const secs = remaining % 60;


        timerElement.textContent =
            `Time remaining: ${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;


        // Highlight when one minute remains.

        timerElement.classList.toggle(
            "urgent",
            remaining <= 60
        );


        if (remaining <= 0) {

            stopQuizTimer();

            quizTimeExpired = true;

            timerElement.textContent =
                "Time's up! Submitting your quiz...";

            onExpire();

        }

    }


    updateTimer();

    quizTimerInterval = window.setInterval(updateTimer, 250);

}


// ==========================================
// 4. FILE VALIDATION AND PREVIEW
// ==========================================

function handleFile(file) {

    if (!file) return false;

    const extension = file.name.split(".").pop().toLowerCase();


    if (!allowedExtensions.includes(extension)) {

        showMessage(
            "Please select a PDF, DOCX or TXT file.",
            true
        );

        fileInput.value = "";

        if (filePreview) filePreview.hidden = true;

        return false;

    }


    if (file.size > MAX_FILE_SIZE) {

        showMessage(
            "File size cannot exceed 10 MB.",
            true
        );

        fileInput.value = "";

        if (filePreview) filePreview.hidden = true;

        return false;

    }


    if (fileName) {
        fileName.textContent = file.name;
    }

    if (filePreview) {
        filePreview.hidden = false;
    }


    stopQuizTimer();

    quizTimeExpired = false;

    showMessage("");

    results.replaceChildren();

    currentQuizId = null;


    console.log("File selected:", file.name);

    console.log("File size:", file.size);


    return true;

}


// ==========================================
// 5. SELECT FILE
// ==========================================

if (fileInput) {

    fileInput.addEventListener("change", function () {

        if (this.files && this.files.length) {

            handleFile(this.files[0]);

        }

    });

}


// ==========================================
// 6. REMOVE SELECTED FILE
// ==========================================

if (removeFile && fileInput) {

    removeFile.addEventListener("click", function () {

        fileInput.value = "";

        if (fileName) {
            fileName.textContent = "";
        }

        if (filePreview) {
            filePreview.hidden = true;
        }


        stopQuizTimer();

        quizTimeExpired = false;

        results.replaceChildren();

        currentQuizId = null;

        showMessage("");

    });

}


// ==========================================
// 7. DRAG AND DROP
// ==========================================

if (dropArea && fileInput) {

    dropArea.addEventListener("dragover", function (event) {

        event.preventDefault();

        dropArea.classList.add("drag-over");

    });


    dropArea.addEventListener("dragleave", function () {

        dropArea.classList.remove("drag-over");

    });


    dropArea.addEventListener("drop", function (event) {

        event.preventDefault();

        dropArea.classList.remove("drag-over");


        const droppedFile = event.dataTransfer?.files?.[0];

        if (!droppedFile) return;


        try {

            const transfer = new DataTransfer();

            transfer.items.add(droppedFile);

            fileInput.files = transfer.files;

        } catch (error) {

            console.error("Unable to attach dropped file:", error);

            showMessage(
                "Please use Browse Files to select your document.",
                true
            );

            return;

        }


        handleFile(droppedFile);

    });

}


// ==========================================
// 8. PDF AND TXT EXPORTS
// ==========================================

async function downloadExport(format, type, quizId) {

    if (!quizId) {

        throw new Error(
            "Quiz ID is missing. Generate a quiz again before downloading."
        );

    }


    const response = await fetch(
        `/export/${format}/${type}`,
        {

            method: "POST",

            headers: getCsrfHeaders({
                "Content-Type": "application/json"
            }),

            credentials: "same-origin",

            body: JSON.stringify({
                quiz_id: quizId
            })

        }
    );


    if (!response.ok) {

        const responseText = await response.text();

        let errorMessage =
            `Download failed (${response.status}).`;


        try {

            const errorData = responseText
                ? JSON.parse(responseText)
                : {};

            errorMessage = errorData.error || errorMessage;

        } catch (error) {

            if (responseText.trim()) {
                errorMessage = responseText.slice(0, 300);
            }

        }

        throw new Error(errorMessage);

    }


    const blob = await response.blob();

    const downloadUrl = URL.createObjectURL(blob);

    const link = document.createElement("a");


    const extension = format === "pdf" ? "pdf" : "txt";

    const filename = type === "answer-key"
        ? `answer-key.${extension}`
        : `question-paper.${extension}`;


    link.href = downloadUrl;

    link.download = filename;

    document.body.appendChild(link);

    link.click();

    link.remove();


    window.setTimeout(() => {

        URL.revokeObjectURL(downloadUrl);

    }, 1000);

}


// ==========================================
// 9. CREATE EXPORT BUTTONS
// ==========================================

function addExportButtons(quizId) {

    const exportContainer = document.createElement("div");

    exportContainer.className = "export-actions";


    const heading = document.createElement("h2");

    heading.textContent = "Download Your Quiz";

    exportContainer.appendChild(heading);


    const buttons = [

        {
            label: "Download Question Paper PDF",
            format: "pdf",
            type: "questions"
        },

        {
            label: "Download Answer Key PDF",
            format: "pdf",
            type: "answer-key"
        },

        {
            label: "Download Question Paper TXT",
            format: "txt",
            type: "questions"
        },

        {
            label: "Download Answer Key TXT",
            format: "txt",
            type: "answer-key"
        }

    ];


    buttons.forEach((item) => {

        const button = document.createElement("button");

        button.type = "button";

        button.className = "export-btn";

        button.textContent = item.label;


        button.addEventListener("click", async () => {

            const originalLabel = item.label;

            button.disabled = true;

            button.textContent = "Preparing download...";


            try {

                await downloadExport(
                    item.format,
                    item.type,
                    quizId
                );

                showMessage(
                    `${originalLabel} downloaded successfully.`
                );

            } catch (error) {

                showMessage(error.message, true);

                console.error("Export error:", error);

            } finally {

                button.disabled = false;

                button.textContent = originalLabel;

            }

        });


        exportContainer.appendChild(button);

    });


    results.appendChild(exportContainer);

}


// ==========================================
// 10. DISPLAY GENERATED MCQs
// PROGRESS + NAVIGATION + TIMER
// ==========================================

function displayQuestions(questions, timeLimitMinutes = 10) {

    results.replaceChildren();


    const heading = document.createElement("h2");

    heading.textContent = "Attempt Your Quiz";


    const instruction = document.createElement("p");

    instruction.textContent =
        "Answer all questions and use the question numbers to navigate.";


    // --------------------------------------
    // COUNTDOWN TIMER
    // --------------------------------------

    const timerElement = document.createElement("div");

    timerElement.className = "quiz-timer";

    timerElement.setAttribute("role", "timer");

    timerElement.setAttribute("aria-live", "polite");


    // --------------------------------------
    // QUIZ PROGRESS BAR
    // --------------------------------------

    const progressWrapper = document.createElement("section");

    progressWrapper.className = "quiz-progress-wrapper";

    progressWrapper.setAttribute(
        "aria-label",
        "Quiz progress"
    );


    const progressLabel = document.createElement("p");

    progressLabel.className = "quiz-progress-label";

    progressLabel.textContent =
        `0 of ${questions.length} answered`;


    const progressTrack = document.createElement("div");

    progressTrack.className = "quiz-progress-track";

    progressTrack.setAttribute("role", "progressbar");

    progressTrack.setAttribute("aria-valuemin", "0");

    progressTrack.setAttribute(
        "aria-valuemax",
        String(questions.length)
    );

    progressTrack.setAttribute("aria-valuenow", "0");

    progressTrack.setAttribute(
        "aria-label",
        "Questions answered"
    );


    const progressFill = document.createElement("div");

    progressFill.className = "quiz-progress-fill";

    progressTrack.appendChild(progressFill);

    progressWrapper.append(
        progressLabel,
        progressTrack
    );


    // --------------------------------------
    // QUESTION NAVIGATION
    // --------------------------------------

    const navigation = document.createElement("nav");

    navigation.className = "question-navigation";

    navigation.setAttribute(
        "aria-label",
        "Navigate between questions"
    );


    const navigationButtons = [];

    const answered = new Array(questions.length).fill(false);


    // --------------------------------------
    // QUIZ CONTAINER
    // --------------------------------------

    const quizContainer = document.createElement("div");

    quizContainer.className = "quiz-container";


    // Set current question.

    function setCurrentQuestion(index) {

        navigationButtons.forEach((button, buttonIndex) => {

            button.classList.toggle(
                "current",
                buttonIndex === index
            );

            button.setAttribute(
                "aria-current",
                buttonIndex === index ? "step" : "false"
            );

        });

    }


    // Update answered questions.

    function updateProgress() {

        const answeredCount = answered.filter(Boolean).length;

        const percentage = questions.length
            ? (answeredCount / questions.length) * 100
            : 0;


        progressLabel.textContent =
            `${answeredCount} of ${questions.length} answered`;


        progressFill.style.width = `${percentage}%`;


        progressTrack.setAttribute(
            "aria-valuenow",
            String(answeredCount)
        );


        navigationButtons.forEach((button, index) => {

            button.classList.toggle(
                "answered",
                answered[index]
            );

            button.setAttribute(
                "aria-label",
                `Question ${index + 1}` +
                `${answered[index] ? ", answered" : ", not answered"}`
            );

        });

    }


    // --------------------------------------
    // CREATE QUESTION CARDS
    // --------------------------------------

    questions.forEach((item, index) => {


        // Question navigation button.

        const navButton = document.createElement("button");

        navButton.type = "button";

        navButton.className = "question-nav-btn";

        navButton.textContent = String(index + 1);


        navButton.addEventListener("click", () => {

            const targetCard = document.getElementById(
                `quiz-question-${index}`
            );

            if (targetCard) {

                targetCard.scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });

                setCurrentQuestion(index);

            }

        });


        navigationButtons.push(navButton);

        navigation.appendChild(navButton);


        // Question card.

        const card = document.createElement("div");

        card.className = "question-card";

        card.id = `quiz-question-${index}`;


        const title = document.createElement("h3");

        title.textContent = `Question ${index + 1}`;


        const question = document.createElement("p");

        question.textContent = item.question;


        const optionsContainer = document.createElement("div");

        optionsContainer.className = "quiz-options";


        // Display answer options.

        (item.options || []).forEach((option, optionIndex) => {

            const label = document.createElement("label");

            label.className = "quiz-option";


            const input = document.createElement("input");

            input.type = "radio";

            input.name = `question-${index}`;

            input.value = option;

            input.id =
                `question-${index}-option-${optionIndex}`;


            input.addEventListener("change", () => {

                answered[index] = true;

                updateProgress();

                setCurrentQuestion(index);

            });


            const optionText = document.createElement("span");

            optionText.textContent = option;


            label.htmlFor = input.id;

            label.append(
                input,
                optionText
            );

            optionsContainer.appendChild(label);

        });


        const feedback = document.createElement("div");

        feedback.className = "question-feedback";

        feedback.hidden = true;


        card.append(
            title,
            question,
            optionsContainer,
            feedback
        );


        quizContainer.appendChild(card);

    });


    setCurrentQuestion(0);

    updateProgress();


    // --------------------------------------
    // SUBMIT QUIZ BUTTON
    // --------------------------------------

    const submitButton = document.createElement("button");

    submitButton.type = "button";

    submitButton.className = "generate-btn";

    submitButton.textContent = "Submit Quiz";


    submitButton.addEventListener("click", async function () {


        if (!currentQuizId) {

            showMessage(
                "Please generate a quiz first.",
                true
            );

            return;

        }


        // Collect selected answers.

        const answers = questions.map((item, index) => {

            const selected = quizContainer.querySelector(
                `input[name="question-${index}"]:checked`
            );

            return selected ? selected.value : null;

        });


        // Validate unanswered questions.

        if (
            answers.some(answer => answer === null) &&
            !quizTimeExpired
        ) {

            showMessage(
                "Please answer all questions before submitting.",
                true
            );


            const firstUnanswered = answers.findIndex(
                answer => answer === null
            );


            const targetCard = document.getElementById(
                `quiz-question-${firstUnanswered}`
            );


            if (targetCard) {

                targetCard.scrollIntoView({
                    behavior: "smooth",
                    block: "center"
                });

                setCurrentQuestion(firstUnanswered);

            }

            return;

        }


        stopQuizTimer();

        submitButton.disabled = true;

        submitButton.textContent = "Checking answers...";

        showMessage("Checking your answers...");


        try {


            const response = await fetch("/api/attempts", {

                method: "POST",

                headers: getCsrfHeaders({
                    "Content-Type": "application/json"
                }),

                credentials: "same-origin",

                body: JSON.stringify({

                    quiz_id: currentQuizId,

                    answers: answers

                })

            });


            const data = await readJsonResponse(response);


            if (!response.ok || data.success === false) {

                throw new Error(
                    data.error || "Quiz submission failed."
                );

            }


            // Display score.

            const scoreBox = document.createElement("div");

            scoreBox.className = "quiz-score";

            scoreBox.textContent =
                `Your Score: ${data.score} / ` +
                `${data.total_questions} (${data.percentage}%)`;


            results.insertBefore(
                scoreBox,
                quizContainer
            );


            // Display detailed feedback.

            const cards = quizContainer.querySelectorAll(
                ".question-card"
            );


            if (Array.isArray(data.results)) {

                data.results.forEach((item, index) => {

                    const card = cards[index];

                    if (!card) return;


                    const feedback = card.querySelector(
                        ".question-feedback"
                    );


                    card.classList.add(
                        item.is_correct ? "correct" : "incorrect"
                    );


                    feedback.textContent =
                        `${item.is_correct ? "Correct!" : "Incorrect!"}\n` +
                        `Your Answer: ${item.selected_answer ?? "Not provided"}\n` +
                        `Correct Answer: ${item.correct_answer ?? "Unavailable"}\n` +
                        `Explanation: ${item.explanation ?? "No explanation provided."}`;


                    feedback.hidden = false;


                    card.querySelectorAll("input").forEach(input => {

                        input.disabled = true;

                    });

                });

            }


            // Disable navigation.

            navigationButtons.forEach(button => {

                button.disabled = true;

            });


            stopQuizTimer();

            submitButton.textContent = "Quiz Submitted";

            showMessage(
                "Your score has been saved successfully!"
            );


            await loadAttemptHistory();

            await loadAnalytics();

        } catch (error) {

            showMessage(error.message, true);

            submitButton.disabled = false;

            submitButton.textContent = "Submit Quiz";

            console.error("Quiz submission error:", error);

        }

    });


    // Display complete quiz interface.

    results.append(
        heading,
        instruction,
        timerElement,
        progressWrapper,
        navigation,
        quizContainer,
        submitButton
    );


    // --------------------------------------
    // START QUIZ TIMER
    // --------------------------------------

    startQuizTimer(
        timeLimitMinutes,
        timerElement,
        () => {

            showMessage(
                "Time is up. Your answers are being submitted.",
                true
            );


            // Preserve existing selections.
            // Unanswered questions will be sent as null.

            quizContainer.querySelectorAll("input").forEach(input => {

                input.disabled = true;

            });


            submitButton.click();

        }
    );

}


// ==========================================
// 11. GENERATE QUIZ USING AJAX
// ==========================================

if (quizForm) {

    quizForm.addEventListener("submit", async function (event) {

        event.preventDefault();


        if (
            !fileInput ||
            !fileInput.files ||
            !fileInput.files.length
        ) {

            showMessage(
                "Please select a PDF, DOCX or TXT file first.",
                true
            );

            return;

        }


        const selectedFile = fileInput.files[0];

        if (!handleFile(selectedFile)) return;


        const formData = new FormData(quizForm);


        if (!formData.get("file")) {

            formData.set("file", selectedFile);

        }


        const originalButtonText = generateBtn.textContent;

        generateBtn.disabled = true;

        generateBtn.textContent = "Generating MCQs...";


        showMessage(
            "Uploading your document and generating MCQs. Please wait..."
        );


        results.replaceChildren();

        currentQuizId = null;


        try {


            const action =
                quizForm.getAttribute("action") || "/generate";


            const response = await fetch(action, {

                method: "POST",

                headers: getCsrfHeaders(),

                credentials: "same-origin",

                body: formData

            });


            const data = await readJsonResponse(response);


            if (!response.ok || data.success === false) {

                throw new Error(
                    data.error ||
                    data.message ||
                    `Generation failed (${response.status}).`
                );

            }


            if (
                !Array.isArray(data.questions) ||
                data.questions.length === 0
            ) {

                throw new Error(
                    "The server returned no MCQs."
                );

            }


            currentQuizId = data.quiz_id ?? null;


            if (!currentQuizId) {

                throw new Error(
                    "MCQs were returned, but the server did not provide a quiz ID."
                );

            }


            // Read the selected time limit.

            const timeLimitInput =
                document.getElementById("quizTimeLimit");


            const timeLimitMinutes = timeLimitInput
                ? Number(timeLimitInput.value)
                : 10;


            // Display quiz, timer, progress and navigation.

            displayQuestions(
                data.questions,
                timeLimitMinutes
            );


            // Add four export buttons.

            addExportButtons(currentQuizId);


            showMessage(
                `Successfully generated ${data.questions.length} MCQs. You can now attempt your quiz.`
            );


            console.log(
                "Quiz generated successfully. Quiz ID:",
                currentQuizId
            );


            await loadQuizHistory();


        } catch (error) {

            showMessage(error.message, true);

            console.error("MCQ generation error:", error);

        } finally {

            generateBtn.disabled = false;

            generateBtn.textContent =
                originalButtonText || "Generate MCQs →";

        }

    });

}


// ==========================================
// PHASE 2.3 - RETAKE SAVED QUIZ
// ==========================================

async function retakeSavedQuiz(quizId, button) {

    const originalText = button.textContent;

    button.disabled = true;
    button.textContent = "Loading quiz...";

    try {

        // Retrieve saved quiz from SQLite through Flask.

        const response = await fetch(`/api/history/${quizId}`, {
            credentials: "same-origin"
        });

        const data = await readJsonResponse(response);

        if (!response.ok || data.success === false) {
            throw new Error(data.error || "Unable to load saved quiz.");
        }

        if (!Array.isArray(data.questions) || data.questions.length === 0) {
            throw new Error("This saved quiz has no questions.");
        }

        // Restore the original quiz ID.
        // A new attempt will be saved against this quiz.

        currentQuizId = data.quiz_id;

        stopQuizTimer();

        // Use the currently selected timer setting.

        const timerInput = document.getElementById("quizTimeLimit");

        const timeLimit = timerInput
            ? Number(timerInput.value)
            : 10;

        // Display the previously generated questions.

        displayQuestions(data.questions, timeLimit);

        // Restore all four download buttons.

        addExportButtons(currentQuizId);

        showMessage(
            `Previous quiz loaded successfully: ${data.filename}`
        );

        // Scroll to the quiz.

        const generatorSection = document.getElementById("generator");

        if (generatorSection) {
            generatorSection.scrollIntoView({
                behavior: "smooth",
                block: "start"
            });
        }

        console.log("Retaking saved quiz:", data.quiz_id);

    } catch (error) {

        showMessage(error.message, true);

        console.error("Retake quiz error:", error);

    } finally {

        button.disabled = false;
        button.textContent = originalText;

    }

}


// ==========================================
// 12. QUIZ HISTORY
// ==========================================

async function loadQuizHistory() {

    const container = document.getElementById("historyList");

    if (!container) return;

    container.textContent = "Loading quiz history...";

    try {

        const response = await fetch("/api/history", {
            credentials: "same-origin"
        });

        const data = await readJsonResponse(response);

        if (!response.ok) {
            throw new Error(
                data.error || "Unable to load quiz history."
            );
        }

        container.replaceChildren();

        if (!Array.isArray(data.history) || data.history.length === 0) {

            container.textContent = "No quizzes generated yet.";

            return;

        }

        data.history.forEach(quiz => {

            const card = document.createElement("div");

            card.className = "history-card";

            const heading = document.createElement("h3");

            heading.textContent = quiz.filename || "Quiz";

            const details = document.createElement("p");

            details.textContent =
                `${quiz.question_count} Questions | ` +
                `${quiz.difficulty} | Topic: ` +
                `${quiz.topic || "Entire document"}`;

            const date = document.createElement("p");

            date.textContent =
                `Created: ${quiz.created_at || "Unknown"}`;

            // Retake button

            const retakeButton = document.createElement("button");

            retakeButton.type = "button";

            retakeButton.className = "retake-btn";

            retakeButton.textContent = "Retake Quiz";

            retakeButton.addEventListener("click", async function () {

                await retakeSavedQuiz(quiz.id, retakeButton);

            });

            card.append(
                heading,
                details,
                date,
                retakeButton
            );

            container.appendChild(card);

        });

    } catch (error) {

        container.textContent =
            "Unable to load quiz history: " + error.message;

        console.error("Quiz history error:", error);

    }

}


// ==========================================
// 13. QUIZ ATTEMPT HISTORY
// ==========================================

async function loadAttemptHistory() {

    const historyContainer =
        document.getElementById("attemptHistoryList");


    if (!historyContainer) return;


    historyContainer.textContent = "Loading attempts...";


    try {

        const response = await fetch("/api/attempts", {
            credentials: "same-origin"
        });

        const data = await readJsonResponse(response);


        if (!response.ok) {

            throw new Error(
                data.error || "Unable to load attempt history."
            );

        }


        historyContainer.replaceChildren();


        if (
            !Array.isArray(data.attempts) ||
            data.attempts.length === 0
        ) {

            historyContainer.textContent =
                "No quiz attempts yet. Complete your first quiz!";

            return;

        }


        data.attempts.forEach(attempt => {

            const card = document.createElement("div");

            card.className = "history-card";


            const heading = document.createElement("h3");

            heading.textContent = attempt.filename || "Quiz";


            const score = document.createElement("p");

            score.textContent =
                `Score: ${attempt.score}/${attempt.total_questions} | ` +
                `Percentage: ${attempt.percentage}%`;


            const topic = document.createElement("p");

            topic.textContent =
                `Topic: ${attempt.topic || "Entire document"}`;


            const date = document.createElement("p");

            date.textContent =
                `Attempt date: ${attempt.created_at || "Unknown"}`;


            card.append(
                heading,
                score,
                topic,
                date
            );

            historyContainer.appendChild(card);

        });


    } catch (error) {

        historyContainer.textContent =
            `Unable to load attempts: ${error.message}`;

        console.error("Attempt history error:", error);

    }

}


const refreshAttempts =
    document.getElementById("refreshAttempts");


if (refreshAttempts) {

    refreshAttempts.addEventListener(
        "click",
        loadAttemptHistory
    );

}


// ==========================================
// 14. INITIAL PAGE LOAD
// ==========================================

loadQuizHistory();

loadAttemptHistory();


// ==========================================
// PHASE 2.4 - PERFORMANCE ANALYTICS
// ==========================================

async function loadAnalytics() {

    const summaryContainer = document.getElementById(
        "analyticsSummary"
    );

    const chartContainer = document.getElementById(
        "analyticsChart"
    );

    if (!summaryContainer || !chartContainer) return;


    summaryContainer.textContent = "Loading statistics...";

    chartContainer.textContent = "Loading performance chart...";


    try {

        const response = await fetch("/api/analytics", {
            credentials: "same-origin"
        });

        const data = await readJsonResponse(response);


        if (!response.ok || data.success === false) {

            throw new Error(
                data.error || "Unable to load analytics."
            );

        }


        const summary = data.summary || {};


        // ----------------------------------
        // DISPLAY STATISTICS CARDS
        // ----------------------------------

        summaryContainer.replaceChildren();


        const statistics = [

            {
                label: "Total Attempts",
                value: summary.total_attempts ?? 0
            },

            {
                label: "Average Score",
                value: `${Number(summary.average_percentage || 0).toFixed(2)}%`
            },

            {
                label: "Highest Score",
                value: `${Number(summary.highest_percentage || 0).toFixed(2)}%`
            },

            {
                label: "Questions Attempted",
                value: summary.total_questions ?? 0
            },

            {
                label: "Correct Answers",
                value: summary.total_correct ?? 0
            },

            {
                label: "Unique Quizzes",
                value: summary.unique_quizzes ?? 0
            }

        ];


        statistics.forEach(item => {

            const card = document.createElement("div");

            card.className = "analytics-card";


            const label = document.createElement("p");

            label.className = "analytics-label";

            label.textContent = item.label;


            const value = document.createElement("h3");

            value.className = "analytics-value";

            value.textContent = item.value;


            card.append(label, value);

            summaryContainer.appendChild(card);

        });


        // ----------------------------------
        // DISPLAY RECENT PERFORMANCE
        // ----------------------------------

        chartContainer.replaceChildren();


        const attempts = data.recent_attempts || [];


        if (!attempts.length) {

            chartContainer.textContent =
                "No quiz attempts available yet.";

            return;

        }


        attempts.forEach(attempt => {

            const row = document.createElement("div");

            row.className = "analytics-bar-row";


            const header = document.createElement("div");

            header.className = "analytics-bar-header";


            const filename = document.createElement("span");

            filename.className = "analytics-filename";

            filename.textContent = attempt.filename || "Quiz";


            const score = document.createElement("strong");

            score.textContent =
                `${attempt.score}/${attempt.total_questions} (${attempt.percentage}%)`;


            header.append(filename, score);


            const track = document.createElement("div");

            track.className = "analytics-bar-track";


            const fill = document.createElement("div");

            fill.className = "analytics-bar-fill";


            const percentage = Math.max(
                0,
                Math.min(100, Number(attempt.percentage) || 0)
            );


            fill.style.width = `${percentage}%`;


            track.appendChild(fill);


            const date = document.createElement("small");

            date.textContent =
                `Attempt date: ${attempt.created_at || "Unknown"}`;


            row.append(
                header,
                track,
                date
            );


            chartContainer.appendChild(row);

        });


        console.log("Performance analytics loaded successfully.");


    } catch (error) {

        summaryContainer.textContent =
            "Unable to load analytics: " + error.message;

        chartContainer.replaceChildren();

        console.error("Analytics error:", error);

    }

}


// Refresh analytics button.

const refreshAnalytics = document.getElementById(
    "refreshAnalytics"
);


if (refreshAnalytics) {

    refreshAnalytics.addEventListener(
        "click",
        loadAnalytics
    );

}


// Load dashboard when website opens.

loadAnalytics();


console.log(
    "AI MCQ Generator script loaded with CSRF protection."
);
