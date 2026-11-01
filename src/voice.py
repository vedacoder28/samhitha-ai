import json
from typing import Sequence
import streamlit.components.v1 as components


def inject_voice_buttons(targets: Sequence[str] | None = None) -> None:
    """Inject browser Web Speech API dictation microphone buttons into target input elements."""
    if targets is None:
        targets = [
            'textarea[data-testid="stChatInputTextArea"]',
            'textarea[aria-label*="Clinical Impression & Plan"]',
            'textarea[aria-label*="Current Medications"]',
            'textarea[aria-label*="Current medications"]',
        ]

    targets_json = json.dumps(list(targets))

    html_code = f"""
    <script>
    (function() {{
        const targets = {targets_json};
        const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

        function attachMicrophone(el) {{
            if (!el || el.dataset.voiceInjected === "true") return;
            el.dataset.voiceInjected = "true";

            const btn = document.createElement("button");
            btn.type = "button";
            btn.innerHTML = "🎤";
            btn.title = SpeechRec ? "Click to speak dictation" : "Voice dictation requires Chrome or Edge";
            btn.style.cssText = `
                position: absolute;
                right: 10px;
                bottom: 10px;
                width: 30px;
                height: 30px;
                border-radius: 50%;
                border: 1px solid #E6E8EC;
                background: #FFFFFF;
                cursor: pointer;
                display: inline-flex;
                align-items: center;
                justify-content: center;
                font-size: 15px;
                z-index: 10;
                transition: all 0.2s ease;
                box-shadow: 0 1px 3px rgba(16,24,40,.08);
            `;

            if (!SpeechRec) {{
                btn.disabled = true;
                btn.style.opacity = "0.5";
                btn.style.cursor = "not-allowed";
            }} else {{
                let recognition = null;
                let isListening = false;

                btn.addEventListener("click", function(e) {{
                    e.preventDefault();
                    e.stopPropagation();

                    if (isListening && recognition) {{
                        recognition.stop();
                        return;
                    }}

                    try {{
                        recognition = new SpeechRec();
                        recognition.lang = "en-US";
                        recognition.continuous = false;
                        recognition.interimResults = false;

                        recognition.onstart = function() {{
                            isListening = true;
                            btn.style.boxShadow = "0 0 0 4px rgba(220, 38, 38, 0.4)";
                            btn.style.borderColor = "#DC2626";
                        }};

                        recognition.onresult = function(event) {{
                            const transcript = event.results[0][0].transcript;
                            const nativeSetter = Object.getOwnPropertyDescriptor(
                                window.HTMLTextAreaElement.prototype, "value"
                            ) || Object.getOwnPropertyDescriptor(
                                window.HTMLInputElement.prototype, "value"
                            );

                            const currentVal = el.value || "";
                            const newVal = currentVal ? currentVal + " " + transcript : transcript;

                            if (nativeSetter && nativeSetter.set) {{
                                nativeSetter.set.call(el, newVal);
                            }} else {{
                                el.value = newVal;
                            }}

                            el.dispatchEvent(new Event("input", {{ bubbles: true }}));
                            el.dispatchEvent(new Event("change", {{ bubbles: true }}));
                        }};

                        recognition.onerror = function() {{
                            isListening = false;
                            btn.style.boxShadow = "0 1px 2px rgba(16,24,40,.06)";
                            btn.style.borderColor = "#E6E8EC";
                        }};

                        recognition.onend = function() {{
                            isListening = false;
                            btn.style.boxShadow = "0 1px 2px rgba(16,24,40,.06)";
                            btn.style.borderColor = "#E6E8EC";
                        }};

                        recognition.start();
                    }} catch (err) {{
                        console.error("Speech recognition error:", err);
                        isListening = false;
                        btn.style.boxShadow = "0 1px 2px rgba(16,24,40,.06)";
                        btn.style.borderColor = "#E6E8EC";
                    }}
                }});
            }}

            if (el.parentElement) {{
                el.parentElement.style.position = "relative";
                el.parentElement.appendChild(btn);
            }}
        }}

        function scanAndInject() {{
            try {{
                const doc = window.parent ? window.parent.document : document;
                for (const t of targets) {{
                    let elements = [];
                    if (t.startsWith("#") || t.startsWith(".") || t.includes("[") || t.includes(">")) {{
                        elements = doc.querySelectorAll(t);
                    }} else {{
                        elements = doc.querySelectorAll(`[aria-label="${{t}}"]`);
                    }}
                    elements.forEach(attachMicrophone);
                }}
            }} catch (e) {{
                console.error("Scan error in voice injector:", e);
            }}
        }}

        scanAndInject();
        const obsDoc = window.parent ? window.parent.document : document;
        const observer = new MutationObserver(() => scanAndInject());
        observer.observe(obsDoc.body, {{ childList: true, subtree: true }});
    }})();
    </script>
    """
    components.html(html_code, height=0)
