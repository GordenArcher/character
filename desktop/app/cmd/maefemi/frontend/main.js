import { Call, Events } from "/wails/runtime.js";

const elements = {
    connectionPill: document.getElementById("connection-pill"),
    refreshButton: document.getElementById("refresh-button"),
    voiceSelect: document.getElementById("voice-select"),
    profileDetail: document.getElementById("profile-detail"),
    textInput: document.getElementById("text-input"),
    streamToggle: document.getElementById("stream-toggle"),
    stopButton: document.getElementById("stop-button"),
    speakButton: document.getElementById("speak-button"),
    statusSpinner: document.getElementById("status-spinner"),
    statusText: document.getElementById("status-text"),
    audioPlayer: document.getElementById("audio-player"),
};

let profiles = [];
let isGenerating = false;
let audioPlaying = false;
let currentAudioURL = null;

const setStatus = (message, tone = "neutral") => {
    elements.statusText.textContent = message;
    elements.statusText.dataset.tone = tone;
};

const selectedProfile = () => {
    const selectedID = elements.voiceSelect.value;
    return profiles.find((profile) => profile.id === selectedID) || null;
};

const updateProfileDetail = () => {
    const profile = selectedProfile();
    if (!profile) {
        elements.profileDetail.textContent = "Choose a ready voice profile.";
        return;
    }
    elements.profileDetail.textContent =
        `${profile.id} · ${profile.language} · ${profile.modelVersion} · ${profile.status}`;
};

const updateControls = () => {
    const profile = selectedProfile();
    const canSpeak = Boolean(
        profile &&
        profile.status === "ready" &&
        elements.textInput.value.trim().length > 0
    );
    elements.speakButton.disabled = isGenerating || !canSpeak;
    // Stop controls synthesis while generating and playback while audio plays.
    elements.stopButton.disabled = !isGenerating && !audioPlaying;
    elements.statusSpinner.classList.toggle("hidden", !isGenerating);
};

const renderProfiles = () => {
    const previousID = elements.voiceSelect.value;
    elements.voiceSelect.replaceChildren();

    if (profiles.length === 0) {
        const option = document.createElement("option");
        option.value = "";
        option.textContent = "No profiles available";
        elements.voiceSelect.append(option);
        elements.voiceSelect.disabled = true;
        updateProfileDetail();
        updateControls();
        return;
    }

    // Preserve an explicit selection; otherwise prefer Mabel only when listed.
    // Never silently point the picker at a different voice when Mabel is absent.
    const previousExists = profiles.some((profile) => profile.id === previousID);
    const mabelExists = profiles.some((profile) => profile.id === "mabel");
    const selectedID = previousExists ? previousID : (mabelExists ? "mabel" : "");

    if (!selectedID) {
        const placeholder = document.createElement("option");
        placeholder.value = "";
        placeholder.textContent = "Select a voice";
        elements.voiceSelect.append(placeholder);
    }
    for (const profile of profiles) {
        const option = document.createElement("option");
        option.value = profile.id;
        option.textContent = `${profile.displayName} (${profile.status})`;
        elements.voiceSelect.append(option);
    }
    elements.voiceSelect.disabled = false;
    elements.voiceSelect.value = selectedID;
    updateProfileDetail();
    updateControls();
};

const refreshSnapshot = async () => {
    elements.refreshButton.disabled = true;
    elements.connectionPill.textContent = "Checking...";
    elements.connectionPill.dataset.state = "checking";
    try {
        const snapshot = await Call.ByName("main.ShellService.GetSnapshot");
        profiles = Array.isArray(snapshot.profiles) ? snapshot.profiles : [];
        renderProfiles();

        if (snapshot.reachable) {
            const ready = profiles.some((profile) => profile.status === "ready");
            elements.connectionPill.textContent = ready ? "Connected" : "No ready voice";
            elements.connectionPill.dataset.state = ready ? "ready" : "warning";
            setStatus(
                snapshot.errorMessage || (ready ? "Ready to speak." : "No ready voice profile."),
                snapshot.errorMessage ? "error" : "neutral"
            );
        } else {
            elements.connectionPill.textContent = "Offline";
            elements.connectionPill.dataset.state = "error";
            setStatus(snapshot.errorMessage || "Voice service is unavailable.", "error");
        }
    } catch (_error) {
        profiles = [];
        renderProfiles();
        elements.connectionPill.textContent = "Offline";
        elements.connectionPill.dataset.state = "error";
        setStatus("Could not reach the MaeFemi shell service.", "error");
    } finally {
        elements.refreshButton.disabled = false;
        updateControls();
    }
};

const releaseAudio = () => {
    elements.audioPlayer.pause();
    elements.audioPlayer.removeAttribute("src");
    elements.audioPlayer.load();
    if (currentAudioURL) {
        URL.revokeObjectURL(currentAudioURL);
        currentAudioURL = null;
    }
    audioPlaying = false;
};

const startSpeech = async () => {
    const profile = selectedProfile();
    const text = elements.textInput.value.trim();
    if (!profile || profile.status !== "ready" || !text) {
        updateControls();
        return;
    }

    releaseAudio();
    isGenerating = true;
    updateControls();
    setStatus("Starting local voice generation...");

    try {
        const result = await Call.ByName("main.ShellService.Speak", {
            text,
            voiceProfileId: profile.id,
            language: profile.language,
            stream: elements.streamToggle.checked,
        });
        if (!result?.accepted) {
            isGenerating = false;
            updateControls();
            setStatus(result?.errorMessage || "Could not start speech.", "error");
        }
    } catch (_error) {
        isGenerating = false;
        updateControls();
        setStatus("Could not start speech.", "error");
    }
};

const stopSpeech = async () => {
    releaseAudio();
    try {
        await Call.ByName("main.ShellService.Stop");
    } catch (_error) {
        isGenerating = false;
    }
    // The cancelled status event may still arrive from Go; show immediate
    // feedback so the Stop button never feels unresponsive.
    isGenerating = false;
    updateControls();
    setStatus("Stopped.");
};

Events.On("speech.status", (event) => {
    const payload = event.data || {};
    if (payload.state === "generating") {
        isGenerating = true;
        setStatus(payload.message || "Generating speech...");
        updateControls();
        return;
    }
    if (payload.state === "error") {
        isGenerating = false;
        audioPlaying = false;
        setStatus(payload.message || "Speech failed.", "error");
        updateControls();
        return;
    }
    if (payload.state === "cancelled") {
        isGenerating = false;
        setStatus(payload.message || "Speech stopped.");
        updateControls();
    }
});

Events.On("speech.audio", (event) => {
    const payload = event.data || {};
    isGenerating = false;
    try {
        const binary = atob(payload.audioBase64);
        const bytes = new Uint8Array(binary.length);
        for (let index = 0; index < binary.length; index += 1) {
            bytes[index] = binary.charCodeAt(index);
        }
        const blob = new Blob([bytes], { type: payload.mimeType || "audio/wav" });
        if (currentAudioURL) {
            URL.revokeObjectURL(currentAudioURL);
        }
        currentAudioURL = URL.createObjectURL(blob);
        elements.audioPlayer.src = currentAudioURL;
        audioPlaying = true;
        setStatus(`Playing ${payload.sampleRateHz} Hz audio...`);
        updateControls();
        const playPromise = elements.audioPlayer.play();
        if (playPromise) {
            playPromise.catch(() => {
                // WKWebView should allow autoplay from the app config; keep a
                // clear fallback message if the platform still blocks it.
                audioPlaying = false;
                updateControls();
                setStatus("Audio playback was blocked by the system.", "error");
            });
        }
    } catch (_error) {
        audioPlaying = false;
        updateControls();
        setStatus("Could not decode generated audio.", "error");
    }
});

elements.audioPlayer.addEventListener("ended", () => {
    audioPlaying = false;
    updateControls();
    setStatus("Ready to speak.");
});

elements.audioPlayer.addEventListener("error", () => {
    audioPlaying = false;
    updateControls();
    setStatus("Could not play generated audio.", "error");
});

elements.voiceSelect.addEventListener("change", () => {
    updateProfileDetail();
    updateControls();
});

elements.textInput.addEventListener("input", updateControls);
elements.refreshButton.addEventListener("click", () => {
    void refreshSnapshot();
});
elements.speakButton.addEventListener("click", () => {
    void startSpeech();
});
elements.stopButton.addEventListener("click", () => {
    void stopSpeech();
});

void refreshSnapshot();
