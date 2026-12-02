import gradio as gr
import requests

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL = "llama3.2:3b"  # Change to your Ollama model name


def chat(message, history):
    messages = []

    for item in history:
        if (
            item["role"] in ("user", "assistant")
            and isinstance(item["content"], str)
        ):
            messages.append({
                "role": item["role"],
                "content": item["content"]
            })

    messages.append({
        "role": "user",
        "content": message
    })

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL,
                "messages": messages,
                "stream": False
            },
            timeout=180
        )
        response.raise_for_status()
        return response.json()["message"]["content"]

    except requests.RequestException as e:
        return f"Unable to reach Ollama: {e}"


demo = gr.ChatInterface(
    fn=chat,
    title="My AI Agent",
    description="Chat with my locally hosted Ollama model."
)

demo.launch(
    share=True,
    server_name="127.0.0.1"
)
