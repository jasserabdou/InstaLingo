import React, { useState, useEffect } from "react";
import { IconButton, Tooltip } from "@mui/material";
import MicIcon from "@mui/icons-material/Mic";
import VolumeUpIcon from "@mui/icons-material/VolumeUp";

// Language code mapping
const languageMap = {
  English: "en-US",
  Spanish: "es-ES",
  French: "fr-FR",
  German: "de-DE",
  Italian: "it-IT",
  Chinese: "zh-CN",
  Japanese: "ja-JP",
  Russian: "ru-RU",
  Arabic: "ar-SA",
  Hindi: "hi-IN",
};

export const SpeechRecognition = ({ language, onTranscript, disabled }) => {
  const [listening, setListening] = useState(false);
  const [recognition, setRecognition] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);

  useEffect(() => {
    let recognitionInstance = null;

    // Initialize speech recognition
    if ("webkitSpeechRecognition" in window || "SpeechRecognition" in window) {
      try {
        const SpeechRecognition =
          window.SpeechRecognition || window.webkitSpeechRecognition;
        recognitionInstance = new SpeechRecognition();

        recognitionInstance.continuous = false;
        recognitionInstance.interimResults = true;

        recognitionInstance.onresult = (event) => {
          const lastResult = event.results.length - 1;
          const transcript = event.results[lastResult][0].transcript;

          // Check if it's a final result
          if (event.results[lastResult].isFinal) {
            console.log("Final transcript:", transcript);
            onTranscript(transcript);
            setListening(false);
          }
        };

        recognitionInstance.onerror = (event) => {
          console.error("Speech recognition error", event.error);
          setErrorMessage(`Speech recognition error: ${event.error}`);
          setListening(false);
        };

        recognitionInstance.onend = () => {
          setListening(false);
        };

        setRecognition(recognitionInstance);
        setErrorMessage(null);
      } catch (error) {
        console.error("Error initializing speech recognition:", error);
        setErrorMessage("Failed to initialize speech recognition");
      }
    } else {
      setErrorMessage("Speech recognition not supported in this browser");
    }

    return () => {
      if (recognitionInstance) {
        try {
          recognitionInstance.abort();
        } catch (err) {
          console.error("Error aborting recognition:", err);
        }
      }
    };
  }, [onTranscript]);
  // Update language when it changes
  useEffect(() => {
    if (recognition && language) {
      // Use correct language code or fallback to English
      const langCode = languageMap[language] || "en-US";
      recognition.lang = langCode;
      console.log(
        `Speech recognition language updated to: ${langCode} (${language})`,
      );
    }
  }, [language, recognition]);
  const startListening = () => {
    if (recognition) {
      try {
        // Stop any existing session first to avoid errors
        try {
          recognition.stop();
        } catch (e) {
          // Ignore errors when stopping, as it might not be active
        }

        // Set the language before starting
        if (language) {
          recognition.lang = languageMap[language] || "en-US";
          console.log(
            `Setting speech recognition language to: ${recognition.lang}`,
          );
        }

        // Short timeout to ensure any previous session is fully stopped
        setTimeout(() => {
          try {
            recognition.start();
            setListening(true);
            setErrorMessage(null);
            console.log("Speech recognition started");
          } catch (startError) {
            console.error("Could not start recognition:", startError);
            setErrorMessage(`Failed to start: ${startError.message}`);
          }
        }, 100);
      } catch (error) {
        console.error("Error preparing recognition:", error);
        setErrorMessage(`Error preparing speech recognition: ${error.message}`);
      }
    } else {
      setErrorMessage("Speech recognition not available");
    }
  };
  return (
    <Tooltip
      title={
        errorMessage ||
        (listening ? "Recording..." : "Record speech for translation")
      }
    >
      <span>
        <IconButton
          onClick={startListening}
          disabled={disabled || listening || !recognition}
          color={errorMessage ? "error" : listening ? "secondary" : "primary"}
          aria-label="Record speech for translation"
        >
          <MicIcon />
        </IconButton>
      </span>
    </Tooltip>
  );
};

export const TextToSpeech = ({ text, language }) => {
  const [voices, setVoices] = useState([]);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakError, setSpeakError] = useState(null);

  useEffect(() => {
    // Load available voices
    const loadVoices = () => {
      try {
        const synth = window.speechSynthesis;
        const availableVoices = synth.getVoices();

        console.log(
          "Available voices:",
          availableVoices.map((v) => ({
            name: v.name,
            lang: v.lang,
            default: v.default,
          })),
        );

        // Log Arabic voices specifically
        const arabicVoices = availableVoices.filter(
          (v) =>
            v.lang === "ar" ||
            v.lang.startsWith("ar-") ||
            v.lang.includes("Arab"),
        );

        if (arabicVoices.length > 0) {
          console.log(
            "Arabic voices available:",
            arabicVoices.map((v) => v.name),
          );
        } else {
          console.log("No Arabic voices found");
        }

        setVoices(availableVoices);
      } catch (error) {
        console.error("Error loading voices:", error);
      }
    };

    if (window.speechSynthesis) {
      loadVoices();

      // Chrome loads voices asynchronously
      if (window.speechSynthesis.onvoiceschanged !== undefined) {
        window.speechSynthesis.onvoiceschanged = loadVoices;
      }
    } else {
      console.error("Speech synthesis not supported in this browser");
    }
  }, []);
  const findVoiceForLanguage = (langCode) => {
    const normalizedLang = langCode.toLowerCase();
    const baseLang = normalizedLang.split("-")[0];

    return (
      voices.find((voice) => voice.lang.toLowerCase() === normalizedLang) ||
      voices.find(
        (voice) => voice.lang.toLowerCase().split("-")[0] === baseLang,
      ) ||
      (baseLang === "ar"
        ? null
        : voices.find((voice) => voice.lang.toLowerCase().startsWith("en")))
    );
  };
  const speakText = () => {
    const synth = window.speechSynthesis;
    if (!text || !synth) {
      setSpeakError("Speech synthesis is not available in this browser.");
      return;
    }

    try {
      synth.cancel();

      const langCode = languageMap[language] || "en-US";
      const utterance = new window.SpeechSynthesisUtterance(text);
      utterance.lang = langCode;
      const voice = findVoiceForLanguage(langCode);

      if (voice) {
        utterance.voice = voice;
      }

      utterance.rate = 1;
      utterance.pitch = 1;
      utterance.volume = 1.0;

      utterance.onstart = () => {
        console.log("Speech started");
        setIsSpeaking(true);
      };

      utterance.onend = () => {
        setIsSpeaking(false);
      };

      utterance.onerror = (event) => {
        console.error("Speech synthesis error:", event);
        setIsSpeaking(false);
        setSpeakError(
          event.error === "voice-unavailable"
            ? `No ${language} speech voice is available on this device.`
            : "Unable to speak this translation.",
        );
      };

      // Ensure speech synthesis is ready before speaking
      if (synth.speaking) {
        synth.cancel();
        // Small delay to ensure cancellation completes
        setTimeout(() => {
          synth.speak(utterance);
        }, 100);
      } else {
        synth.speak(utterance);
      }

      // Chrome sometimes pauses after 15 seconds
      // This is a workaround for the Chrome bug
      const chromeWorkaround = setInterval(() => {
        if (!synth.speaking) {
          clearInterval(chromeWorkaround);
          return;
        }
        synth.pause();
        synth.resume();
      }, 14000);
    } catch (error) {
      console.error("Error during speech synthesis:", error);
      setIsSpeaking(false);
      setSpeakError("Unable to speak this translation.");
    }
  };

  // Reset error state after 5 seconds
  useEffect(() => {
    if (speakError) {
      const timer = setTimeout(() => setSpeakError(null), 5000);
      return () => clearTimeout(timer);
    }
  }, [speakError]);

  const handleSpeakClick = () => {
    try {
      setSpeakError(null);
      speakText();
    } catch (err) {
      console.error("Error in speak handler:", err);
      setSpeakError("Failed to speak text");
    }
  };

  return (
    <Tooltip
      title={
        speakError || (isSpeaking ? "Speaking..." : "Listen to translation")
      }
    >
      <span>
        <IconButton
          onClick={handleSpeakClick}
          disabled={!text || !window.speechSynthesis}
          color={speakError ? "error" : isSpeaking ? "secondary" : "primary"}
          aria-label="Listen to translation"
        >
          <VolumeUpIcon />
        </IconButton>
      </span>
    </Tooltip>
  );
};
