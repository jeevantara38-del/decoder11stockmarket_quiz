// DECODER Quiz Controller & Offline-First Sync Script

document.addEventListener("DOMContentLoaded", () => {
    const quizContainer = document.getElementById("quiz-container");
    if (!quizContainer) return;

    // Quiz State Variables
    let questions = [];
    let currentQuestionIndex = 0;
    let selectedAnswers = {}; // {question_id: selected_option_index}
    let timerInterval = null;
    let timeRemaining = 0;
    let warningCount = 0;
    const maxWarnings = 2;
    let quizActive = false;
    let isOnline = navigator.onLine;
    let networkCheckInterval = null;

    // DOM Elements
    const startQuizBtn = document.getElementById("start-quiz-btn");
    const quizWelcome = document.getElementById("quiz-welcome");
    const quizContent = document.getElementById("quiz-content");
    const questionEl = document.getElementById("question-text");
    const optionsGrid = document.getElementById("options-grid");
    const timerDisplay = document.getElementById("timer-display");
    const currentQDisplay = document.getElementById("current-q-num");
    const totalQDisplay = document.getElementById("total-q-num");
    const prevBtn = document.getElementById("prev-btn");
    const nextBtn = document.getElementById("next-btn");
    const progressBarFill = document.getElementById("progress-bar-fill");
    
    // Connectivity Elements
    const netStatusBadge = document.getElementById("network-status-badge");
    const netPulseDot = document.getElementById("network-pulse-dot");
    const netStatusText = document.getElementById("network-status-text");

    // Anti-cheat Overlay elements
    const warningOverlay = document.getElementById("warning-overlay");
    const warningText = document.getElementById("warning-text");
    const resumeQuizBtn = document.getElementById("resume-quiz-btn");

    // Initialize Network Monitor
    startNetworkMonitor();

    // 1. Initial State Check:
    // If there is an active session, restore it.
    // If not, download the quiz content in the background (if online) to prepare for offline start!
    checkOrDownloadQuiz();

    // Event Listeners
    if (startQuizBtn) {
        startQuizBtn.addEventListener("click", startQuiz);
    }
    if (prevBtn) {
        prevBtn.addEventListener("click", () => {
            if (currentQuestionIndex > 0) {
                loadQuestion(currentQuestionIndex - 1);
            }
        });
    }
    if (nextBtn) {
        nextBtn.addEventListener("click", () => {
            if (selectedAnswers[questions[currentQuestionIndex].id] === undefined) {
                alert("Please select an answer to proceed.");
                return;
            }

            if (currentQuestionIndex === questions.length - 1) {
                submitQuiz();
            } else {
                loadQuestion(currentQuestionIndex + 1);
            }
        });
    }
    if (resumeQuizBtn) {
        resumeQuizBtn.addEventListener("click", () => {
            warningOverlay.style.display = "none";
        });
    }

    // -------------------------------------------------------------
    // CONNECTIVITY MONITORING & AUTO-SYNC QUEUE
    // -------------------------------------------------------------
    function startNetworkMonitor() {
        window.addEventListener("online", () => setOnlineState(true));
        window.addEventListener("offline", () => setOnlineState(false));

        networkCheckInterval = setInterval(async () => {
            try {
                const controller = new AbortController();
                const timeoutId = setTimeout(() => controller.abort(), 2000);
                const response = await fetch("/api/ping", { signal: controller.signal });
                clearTimeout(timeoutId);
                if (response.ok) {
                    setOnlineState(true);
                } else {
                    setOnlineState(false);
                }
            } catch (e) {
                setOnlineState(false);
            }
        }, 5000);
    }

    function setOnlineState(online) {
        if (isOnline === online) return;
        isOnline = online;

        const pauseOverlay = document.getElementById("network-pause-overlay");

        if (online) {
            netStatusBadge.className = "network-badge online";
            netPulseDot.style.backgroundColor = "var(--accent-green)";
            netPulseDot.style.boxShadow = "0 0 8px var(--accent-green)";
            netStatusText.textContent = "Network Connected ✅";
            
            showToastBanner("Internet Restored. Auto-syncing answers...");
            
            // Sync answers or submit queued attempts
            syncAnswersToServer();
            syncQueuedSubmissions();
            
            if (quizActive && pauseOverlay) {
                pauseOverlay.style.display = "flex";
            }
            
            if (!quizActive) {
                checkOrDownloadQuiz();
            }
        } else {
            netStatusBadge.className = "network-badge offline";
            netPulseDot.style.backgroundColor = "#ff9e00";
            netPulseDot.style.boxShadow = "0 0 8px #ff9e00";
            netStatusText.textContent = "Offline Mode ⚠️";
            
            showToastBanner("Connection lost. Offline Mode Active.");

            if (quizActive && pauseOverlay) {
                pauseOverlay.style.display = "none";
            }
            
            if (!quizActive) {
                checkOrDownloadQuiz();
            }
        }
    }

    function showToastBanner(message) {
        const existing = document.querySelector(".sync-banner");
        if (existing) existing.remove();

        const banner = document.createElement("div");
        banner.className = "sync-banner";
        banner.innerHTML = `<span>🔄</span> ${message}`;
        document.body.appendChild(banner);

        setTimeout(() => {
            banner.style.animation = "slideUp 0.3s ease-in reverse forwards";
            setTimeout(() => banner.remove(), 300);
        }, 3000);
    }

    // -------------------------------------------------------------
    // PRE-DOWNLOAD AND SESSION RESUME CONTROLS
    // -------------------------------------------------------------
    async function checkOrDownloadQuiz() {
        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        const cacheRaw = localStorage.getItem("offline_quiz_cache");

        if (settingsRaw && cacheRaw) {
            const settings = JSON.parse(settingsRaw);
            const cache = JSON.parse(cacheRaw);

            if (settings.status === "submitted_offline" || localStorage.getItem("offline_submission")) {
                disableStartButton("Quiz Completed Offline. Reconnect to Sync.");
                let statusEl = document.getElementById("download-status-text");
                if (!statusEl) {
                    statusEl = document.createElement("div");
                    statusEl.id = "download-status-text";
                    statusEl.style.fontSize = "0.8rem";
                    statusEl.style.marginTop = "10px";
                    startQuizBtn.parentNode.appendChild(statusEl);
                }
                statusEl.style.color = "#ff9e00";
                statusEl.innerHTML = "⚠️ You have completed the quiz offline. Please connect to the internet to sync your score.";
                return;
            }

            if (settings.status === "active") {
                // Resume active session
                const startTime = new Date(settings.start_time);
                const elapsedSeconds = Math.floor((new Date() - startTime) / 1000);
                
                if (elapsedSeconds >= settings.time_limit) {
                    clearLocalQuizCache();
                    alert("Time limit expired while page was closed.");
                    window.location.href = "/dashboard";
                    return;
                }

                const durationLeft = settings.time_limit - elapsedSeconds;
                questions = cache.map(item => ({
                    id: item.id,
                    question: item.question,
                    options: item.options
                }));
                selectedAnswers = settings.answers || {};

                startQuizWithData(questions, durationLeft);
                return;
            } else if (settings.status === "downloaded") {
                // Already downloaded and ready to go!
                questions = cache.map(item => ({
                    id: item.id,
                    question: item.question,
                    options: item.options
                }));
                enableStartButton(true, isOnline);
                return;
            }
        }

        // Not downloaded yet. If online, fetch and cache immediately!
        if (isOnline) {
            disableStartButton("Downloading secure quiz desk...");
            try {
                const response = await fetch("/api/quiz/start", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" }
                });
                const data = await response.json();

                if (!data.success) {
                    disableStartButton("Quiz currently closed or unavailable.");
                    return;
                }

                questions = data.questions;

                // Cache to local storage
                const settings = {
                    quiz_id: data.quiz_id || 1,
                    time_limit: data.time_limit,
                    time_remaining: data.time_limit,
                    start_time: null, // set when user clicks start
                    status: "downloaded",
                    answers: {}
                };

                const cacheData = questions.map(q => ({
                    id: q.id,
                    question: q.question,
                    options: q.options,
                    correct_enc: q.correct_enc,
                    selected_answer: null,
                    saved_time: null
                }));

                localStorage.setItem("offline_quiz_settings", JSON.stringify(settings));
                localStorage.setItem("offline_quiz_cache", JSON.stringify(cacheData));

                enableStartButton(true, isOnline);
            } catch (e) {
                console.error("Failed to download quiz:", e);
                disableStartButton("Failed to initialize. Check connection.");
            }
        } else {
            disableStartButton("No internet connection. Cannot download quiz.");
        }
    }

    function disableStartButton(message) {
        if (!startQuizBtn) return;
        startQuizBtn.disabled = true;
        startQuizBtn.textContent = message;
        startQuizBtn.style.opacity = "0.6";
        
        let statusEl = document.getElementById("download-status-text");
        if (!statusEl) {
            statusEl = document.createElement("div");
            statusEl.id = "download-status-text";
            statusEl.style.fontSize = "0.8rem";
            statusEl.style.color = "var(--accent-red)";
            statusEl.style.marginTop = "10px";
            startQuizBtn.parentNode.appendChild(statusEl);
        }
        statusEl.textContent = "Internet required to download quiz ❌";
    }

    function enableStartButton(enable, online) {
        if (!startQuizBtn) return;
        
        if (online) {
            // Disable start button when online to force offline start
            startQuizBtn.disabled = true;
            startQuizBtn.style.opacity = "0.6";
            startQuizBtn.textContent = "Go Offline to Start Quiz";
        } else {
            // Enable when offline
            startQuizBtn.disabled = false;
            startQuizBtn.style.opacity = "1";
            startQuizBtn.textContent = "Start Quiz (Offline Mode)";
        }

        let statusEl = document.getElementById("download-status-text");
        if (!statusEl) {
            statusEl = document.createElement("div");
            statusEl.id = "download-status-text";
            statusEl.style.fontSize = "0.85rem";
            statusEl.style.marginTop = "12px";
            statusEl.style.fontWeight = "600";
            startQuizBtn.parentNode.appendChild(statusEl);
        }
        
        if (online) {
            statusEl.style.color = "#ff9e00";
            statusEl.innerHTML = "🔒 Quiz downloaded & prepared. Please turn off your internet/WiFi to start the quiz.";
        } else {
            statusEl.style.color = "var(--accent-green)";
            statusEl.innerHTML = "✅ Offline mode active. Security verified. Click start to begin!";
        }
    }

    // -------------------------------------------------------------
    // PLAYING THE QUIZ
    // -------------------------------------------------------------
    function startQuiz() {
        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        const cacheRaw = localStorage.getItem("offline_quiz_cache");

        if (!settingsRaw || !cacheRaw) {
            alert("Quiz files missing. Please reconnect to download quiz.");
            return;
        }

        const settings = JSON.parse(settingsRaw);
        const cache = JSON.parse(cacheRaw);

        // Update settings status to active and record local start time
        settings.start_time = new Date().toISOString();
        settings.status = "active";
        localStorage.setItem("offline_quiz_settings", JSON.stringify(settings));

        questions = cache.map(item => ({
            id: item.id,
            question: item.question,
            options: item.options
        }));

        startQuizWithData(questions, settings.time_limit);
    }

    function startQuizWithData(downloadedQuestions, durationLeft) {
        questions = downloadedQuestions;
        timeRemaining = durationLeft;
        totalQDisplay.textContent = questions.length;

        quizWelcome.style.display = "none";
        quizContent.style.display = "block";
        quizActive = true;

        enableAntiCheat();
        loadQuestion(currentQuestionIndex);
        startTimer();

        // Check if online at startup and show pause overlay
        const pauseOverlay = document.getElementById("network-pause-overlay");
        if (isOnline && pauseOverlay) {
            pauseOverlay.style.display = "flex";
        }
    }

    function loadQuestion(index) {
        if (index < 0 || index >= questions.length) return;

        currentQuestionIndex = index;
        currentQDisplay.textContent = index + 1;

        const q = questions[index];
        questionEl.textContent = q.question;

        // Progress Fill Bar
        const progressPercent = (index / questions.length) * 100;
        progressBarFill.style.width = `${progressPercent}%`;

        // Render Options
        optionsGrid.innerHTML = "";
        q.options.forEach((opt) => {
            const card = document.createElement("div");
            card.className = "option-card";
            if (selectedAnswers[q.id] === opt.index) {
                card.classList.add("selected");
            }

            card.innerHTML = `
                <div class="option-index">${getLetter(opt.index)}</div>
                <div class="option-text">${escapeHTML(opt.text)}</div>
            `;

            card.addEventListener("click", () => {
                selectedAnswers[q.id] = opt.index;

                document.querySelectorAll(".option-card").forEach(el => el.classList.remove("selected"));
                card.classList.add("selected");
                nextBtn.disabled = false;

                // Save cell response locally
                autosaveAnswerLocally(q.id, opt.index);
            });

            optionsGrid.appendChild(card);
        });

        // Previous button state
        if (index === 0) {
            prevBtn.style.display = "none";
        } else {
            prevBtn.style.display = "block";
        }

        if (index === questions.length - 1) {
            nextBtn.textContent = "Submit Quiz";
        } else {
            nextBtn.textContent = "Next Question";
        }

        nextBtn.disabled = selectedAnswers[q.id] === undefined;
    }

    function autosaveAnswerLocally(questionId, selectedOption) {
        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        if (settingsRaw) {
            const settings = JSON.parse(settingsRaw);
            settings.answers[questionId] = selectedOption;
            localStorage.setItem("offline_quiz_settings", JSON.stringify(settings));
        }

        const cacheRaw = localStorage.getItem("offline_quiz_cache");
        if (cacheRaw) {
            const cache = JSON.parse(cacheRaw);
            const item = cache.find(q => q.id === questionId);
            if (item) {
                item.selected_answer = selectedOption;
                item.saved_time = new Date().toISOString();
            }
            localStorage.setItem("offline_quiz_cache", JSON.stringify(cache));
        }

        // If online, auto sync answer selections immediately in background
        if (isOnline) {
            syncAnswersToServer();
        }
    }

    function getLetter(index) {
        const letters = { 1: "A", 2: "B", 3: "C", 4: "D" };
        return letters[index] || "•";
    }

    // Timer Tick
    function startTimer() {
        updateTimerDisplay();
        timerInterval = setInterval(() => {
            // Pause countdown timer if online (quiz is paused)
            if (isOnline) {
                return;
            }
            timeRemaining--;
            updateTimerDisplay();

            if (timeRemaining <= 10) {
                timerDisplay.classList.add("warning");
            }

            if (timeRemaining <= 0) {
                clearInterval(timerInterval);
                alert("Time has expired! Submitting answers.");
                submitQuiz(true);
            }
        }, 1000);
    }

    function updateTimerDisplay() {
        const mins = Math.max(0, Math.floor(timeRemaining / 60));
        const secs = Math.max(0, timeRemaining % 60);
        timerDisplay.textContent = `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    }

    // -------------------------------------------------------------
    // PROGRESS SYNC AND SUBMISSIONS
    // -------------------------------------------------------------
    async function syncAnswersToServer() {
        if (!isOnline) return;
        
        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        if (!settingsRaw) return;
        
        const settings = JSON.parse(settingsRaw);
        if (settings.status !== "active") return;

        try {
            await fetch("/api/quiz/sync_answers", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ answers: settings.answers })
            });
        } catch (e) {
            console.error("Progress sync failed:", e);
        }
    }

    async function submitQuiz() {
        if (!quizActive) return;
        quizActive = false;

        clearInterval(timerInterval);
        disableAntiCheat();

        nextBtn.disabled = true;
        nextBtn.textContent = "Submitting answers...";

        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        let quizSettings = {};
        if (settingsRaw) {
            quizSettings = JSON.parse(settingsRaw);
            quizSettings.status = "submitted";
            localStorage.setItem("offline_quiz_settings", JSON.stringify(quizSettings));
        }

        const timeTaken = quizSettings.time_limit - timeRemaining;

        const submissionPayload = {
            answers: selectedAnswers,
            time_taken: timeTaken,
            quiz_id: quizSettings.quiz_id || 1,
            submitted_at: new Date().toISOString()
        };

        if (isOnline) {
            try {
                const response = await fetch("/api/quiz/submit", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify(submissionPayload)
                });
                const data = await response.json();

                if (data.success) {
                    clearLocalQuizCache();
                    window.location.href = `/dashboard?submitted=true&score=${data.score}&total=${data.total}&time=${data.time_taken}`;
                } else {
                    alert(data.message || "Failed to submit answers.");
                    window.location.href = "/dashboard";
                }
            } catch (err) {
                console.error("Submission failed, fallback to offline queue:", err);
                queueOfflineSubmission(submissionPayload);
            }
        } else {
            queueOfflineSubmission(submissionPayload);
        }
    }

    function queueOfflineSubmission(payload) {
        // Calculate score offline
        const cacheRaw = localStorage.getItem("offline_quiz_cache");
        let offlineScore = 0;
        let totalQuestions = 0;

        if (cacheRaw) {
            const cache = JSON.parse(cacheRaw);
            totalQuestions = cache.length;
            cache.forEach(item => {
                const selected = selectedAnswers[item.id];
                if (selected !== undefined && item.correct_enc) {
                    const decryptedCorrect = decryptAnswer(item.correct_enc);
                    if (decryptedCorrect === selected) {
                        offlineScore++;
                    }
                }
            });
        }

        payload.score = offlineScore;
        payload.total = totalQuestions;
        localStorage.setItem("offline_submission", JSON.stringify(payload));
        
        const settingsRaw = localStorage.getItem("offline_quiz_settings");
        if (settingsRaw) {
            const settings = JSON.parse(settingsRaw);
            settings.status = "submitted_offline";
            localStorage.setItem("offline_quiz_settings", JSON.stringify(settings));
        }

        alert(`Quiz saved offline! Score: ${offlineScore}/${totalQuestions}. Answers will sync when connection returns.`);
        window.location.href = `/dashboard?offline_complete=true&score=${offlineScore}&total=${totalQuestions}&time=${payload.time_taken}`;
    }

    function decryptAnswer(encVal) {
        try {
            const decoded = atob(encVal);
            const num = parseInt(decoded);
            return (num - 7) / 13;
        } catch (e) {
            return null;
        }
    }

    async function syncQueuedSubmissions() {
        const queuedSubmission = localStorage.getItem("offline_submission");
        if (!queuedSubmission) return;

        console.log("Synchronizing offline attempts to Flask server...");
        const payload = JSON.parse(queuedSubmission);

        try {
            const response = await fetch("/api/quiz/submit", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    answers: payload.answers,
                    time_taken: payload.time_taken
                })
            });
            const data = await response.json();
            if (data.success) {
                console.log("Auto-sync completed. Local submission cleared.");
                localStorage.removeItem("offline_submission");
                clearLocalQuizCache();
                showToastBanner("Offline results synced successfully!");
            }
        } catch (err) {
            console.error("Auto-sync failed:", err);
        }
    }

    function clearLocalQuizCache() {
        localStorage.removeItem("offline_quiz_settings");
        localStorage.removeItem("offline_quiz_cache");
    }

    // -------------------------------------------------------------
    // ANTI-CHEAT CONTROLLER
    // -------------------------------------------------------------
    function enableAntiCheat() {
        document.addEventListener("contextmenu", preventDefaultAction);
        document.addEventListener("keydown", preventInspectKeys);
        window.addEventListener("beforeunload", beforeUnloadWarning);
        document.addEventListener("visibilitychange", handleVisibilityChange);
        window.addEventListener("blur", handleWindowBlur);
    }

    function disableAntiCheat() {
        document.removeEventListener("contextmenu", preventDefaultAction);
        document.removeEventListener("keydown", preventInspectKeys);
        window.removeEventListener("beforeunload", beforeUnloadWarning);
        document.removeEventListener("visibilitychange", handleVisibilityChange);
        window.removeEventListener("blur", handleWindowBlur);
    }

    function preventDefaultAction(e) {
        e.preventDefault();
    }

    function preventInspectKeys(e) {
        if (e.keyCode === 123) { // F12
            e.preventDefault();
            alert("Developer console is disabled during the quiz.");
            return false;
        }
        if (e.ctrlKey && (e.shiftKey && (e.keyCode === 73 || e.keyCode === 74 || e.keyCode === 67) || e.keyCode === 85 || e.keyCode === 82)) {
            e.preventDefault();
            alert("Browser actions are restricted during the quiz.");
            return false;
        }
        if (e.keyCode === 116 || (e.metaKey && e.keyCode === 82)) { // F5 / Reload
            e.preventDefault();
            alert("Reload is disabled during the quiz.");
            return false;
        }
    }

    function beforeUnloadWarning(e) {
        if (quizActive) {
            const message = "Warning: Leaving this page will submit your quiz with current answers!";
            e.returnValue = message;
            return message;
        }
    }

    function handleVisibilityChange() {
        if (document.visibilityState === "hidden") {
            triggerCheatWarning();
        }
    }

    function handleWindowBlur() {
        triggerCheatWarning();
    }

    function triggerCheatWarning() {
        if (!quizActive) return;
        warningCount++;
        
        if (warningCount > maxWarnings) {
            disableAntiCheat();
            clearInterval(timerInterval);
            warningOverlay.style.display = "none";
            alert("Maximum tab switches exceeded! Your quiz has been auto-submitted.");
            submitQuiz(true);
        } else {
            warningText.textContent = `Warning ${warningCount}/${maxWarnings}: Tab switching/App switching is strictly prohibited! The next violation will auto-submit your quiz.`;
            warningOverlay.style.display = "flex";
        }
    }

    function escapeHTML(str) {
        return str
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }
});
