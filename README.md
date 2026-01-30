# 📞 AI Phone System

**An intelligent voice assistant that answers your phone calls.**

Turn any phone number into an AI-powered receptionist. Handle calls, take messages, book appointments, and more - all with natural conversation.

## Features

- 🎙️ **Speech-to-Text** - Real-time transcription with Whisper
- 🗣️ **Text-to-Speech** - Natural voice responses with ElevenLabs/OpenAI TTS
- 🧠 **AI Conversations** - Powered by GPT-4/Claude
- 📅 **Calendar Integration** - Book appointments automatically
- 📝 **Message Taking** - Transcribe and forward voicemails
- 🔄 **Call Transfer** - Route to humans when needed
- 📊 **Analytics Dashboard** - Track call metrics

## Architecture

```
                    ┌─────────────────┐
    Phone Call ───▶ │  Twilio/VoIP   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │   AI Phone      │
                    │   Controller    │
                    └────────┬────────┘
                             │
        ┌────────────────────┼────────────────────┐
        │                    │                    │
┌───────▼───────┐   ┌───────▼───────┐   ┌───────▼───────┐
│  Speech-to-   │   │      LLM      │   │   Text-to-    │
│    Text       │   │   (GPT-4)     │   │    Speech     │
│  (Whisper)    │   │               │   │ (ElevenLabs)  │
└───────────────┘   └───────────────┘   └───────────────┘
```

## Quick Start

```bash
# Install
pip install ai-phone-system

# Configure
export TWILIO_ACCOUNT_SID=xxx
export TWILIO_AUTH_TOKEN=xxx
export OPENAI_API_KEY=xxx
export ELEVENLABS_API_KEY=xxx

# Run
ai-phone run --port 5000
```

## Configuration

```yaml
# config.yaml
business:
  name: "Acme Corp"
  hours: "9am-5pm Mon-Fri"
  timezone: "America/New_York"

voice:
  provider: elevenlabs
  voice_id: "rachel"
  
ai:
  provider: openai
  model: gpt-4
  system_prompt: |
    You are the receptionist for {business_name}.
    Be friendly, professional, and helpful.
    Our hours are {business_hours}.

actions:
  - name: book_appointment
    description: "Book a meeting or appointment"
    calendar: google_calendar
    
  - name: take_message
    description: "Take a message for someone"
    forward_to: email
    
  - name: transfer_call
    description: "Transfer to a human"
    numbers:
      - name: "Sales"
        number: "+1234567890"
      - name: "Support"
        number: "+0987654321"
```

## How It Works

1. **Incoming Call** - Twilio receives call, connects to your server
2. **Listen** - Whisper transcribes caller speech in real-time
3. **Think** - GPT-4 processes the conversation and decides response
4. **Speak** - ElevenLabs generates natural speech
5. **Act** - Execute actions (book, transfer, take message)
6. **Loop** - Continue conversation until resolved

## Conversation Example

```
📞 Incoming call from +1 (555) 123-4567

Caller: "Hi, I'd like to schedule an appointment with Dr. Smith"

AI: "Of course! I'd be happy to help you schedule an appointment 
     with Dr. Smith. What day works best for you?"

Caller: "How about next Tuesday afternoon?"

AI: "I have availability on Tuesday at 2:00 PM and 3:30 PM. 
     Which would you prefer?"

Caller: "3:30 works great"

AI: "Perfect! I've booked you for Tuesday at 3:30 PM with Dr. Smith.
     Can I get your name for the appointment?"

Caller: "John Wilson"

AI: "All set, John! Your appointment is confirmed for Tuesday at 
     3:30 PM. You'll receive a confirmation text shortly. Is there
     anything else I can help you with?"

Caller: "No, that's all. Thanks!"

AI: "You're welcome! Have a great day, goodbye!"

📱 SMS sent to +1 (555) 123-4567: "Your appointment with Dr. Smith 
   is confirmed for Tuesday at 3:30 PM"
```

## API

```python
from ai_phone import PhoneSystem, Action

# Initialize
phone = PhoneSystem(config_path="config.yaml")

# Custom action
@phone.action("check_order")
async def check_order(order_id: str) -> str:
    status = await get_order_status(order_id)
    return f"Order {order_id} is {status}"

# Start server
phone.run(port=5000)
```

## Webhooks

Configure Twilio to point to your server:

- Voice URL: `https://your-server.com/voice`
- Status Callback: `https://your-server.com/status`

## Dashboard

Access the dashboard at `http://localhost:5000/dashboard`:

- 📊 Call volume over time
- ⏱️ Average call duration
- 🎯 Action completion rates
- 📝 Call transcripts

## License

MIT
