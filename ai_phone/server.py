#!/usr/bin/env python3
"""
AI Phone System - Main Server
Handles incoming calls and manages AI conversations
"""

import asyncio
import json
import os
import base64
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Callable, Any
from dataclasses import dataclass, field
from pathlib import Path

# Web framework
from aiohttp import web
import aiohttp

# Twilio
try:
    from twilio.twiml.voice_response import VoiceResponse, Gather, Say
    from twilio.rest import Client as TwilioClient
    TWILIO_AVAILABLE = True
except ImportError:
    TWILIO_AVAILABLE = False


# ============= CONFIGURATION =============

@dataclass
class VoiceConfig:
    provider: str = "elevenlabs"  # elevenlabs, openai, google
    voice_id: str = "rachel"
    api_key: Optional[str] = None


@dataclass
class AIConfig:
    provider: str = "openai"
    model: str = "gpt-4"
    api_key: Optional[str] = None
    system_prompt: str = "You are a helpful phone receptionist."


@dataclass
class BusinessConfig:
    name: str = "Business"
    hours: str = "9am-5pm"
    timezone: str = "UTC"


@dataclass
class PhoneConfig:
    business: BusinessConfig = field(default_factory=BusinessConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    twilio_account_sid: Optional[str] = None
    twilio_auth_token: Optional[str] = None


# ============= SPEECH SERVICES =============

class SpeechToText:
    """Whisper-based speech recognition"""
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
    
    async def transcribe(self, audio_data: bytes, format: str = "wav") -> str:
        """Transcribe audio to text"""
        async with aiohttp.ClientSession() as session:
            data = aiohttp.FormData()
            data.add_field('file', audio_data, 
                          filename=f'audio.{format}',
                          content_type=f'audio/{format}')
            data.add_field('model', 'whisper-1')
            
            async with session.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                data=data
            ) as response:
                result = await response.json()
                return result.get("text", "")


class TextToSpeech:
    """Text-to-speech with multiple providers"""
    
    def __init__(self, config: VoiceConfig):
        self.config = config
        self.api_key = config.api_key or os.getenv(
            "ELEVENLABS_API_KEY" if config.provider == "elevenlabs" 
            else "OPENAI_API_KEY"
        )
    
    async def synthesize(self, text: str) -> bytes:
        """Convert text to speech audio"""
        if self.config.provider == "elevenlabs":
            return await self._elevenlabs(text)
        elif self.config.provider == "openai":
            return await self._openai(text)
        else:
            raise ValueError(f"Unknown TTS provider: {self.config.provider}")
    
    async def _elevenlabs(self, text: str) -> bytes:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{self.config.voice_id}",
                headers={
                    "xi-api-key": self.api_key,
                    "Content-Type": "application/json"
                },
                json={
                    "text": text,
                    "model_id": "eleven_monolingual_v1",
                    "voice_settings": {
                        "stability": 0.5,
                        "similarity_boost": 0.75
                    }
                }
            ) as response:
                return await response.read()
    
    async def _openai(self, text: str) -> bytes:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.openai.com/v1/audio/speech",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": "tts-1",
                    "input": text,
                    "voice": self.config.voice_id or "nova"
                }
            ) as response:
                return await response.read()


# ============= AI CONVERSATION =============

class ConversationAI:
    """AI-powered conversation handler"""
    
    def __init__(self, config: AIConfig, business: BusinessConfig):
        self.config = config
        self.business = business
        self.api_key = config.api_key or os.getenv(
            "ANTHROPIC_API_KEY" if config.provider == "anthropic"
            else "OPENAI_API_KEY"
        )
        self.conversations: Dict[str, List[dict]] = {}
        self.actions: Dict[str, Callable] = {}
    
    def get_system_prompt(self) -> str:
        return self.config.system_prompt.format(
            business_name=self.business.name,
            business_hours=self.business.hours,
            timezone=self.business.timezone
        )
    
    def register_action(self, name: str, description: str, handler: Callable):
        """Register a callable action"""
        self.actions[name] = {
            "description": description,
            "handler": handler
        }
    
    async def respond(self, call_id: str, user_message: str) -> dict:
        """Generate AI response"""
        if call_id not in self.conversations:
            self.conversations[call_id] = []
        
        self.conversations[call_id].append({
            "role": "user",
            "content": user_message
        })
        
        # Build messages
        messages = [
            {"role": "system", "content": self.get_system_prompt()}
        ] + self.conversations[call_id]
        
        # Get AI response
        if self.config.provider == "openai":
            response = await self._openai_complete(messages)
        elif self.config.provider == "anthropic":
            response = await self._anthropic_complete(messages)
        else:
            response = {"text": "I'm sorry, I'm having trouble understanding.", "action": None}
        
        self.conversations[call_id].append({
            "role": "assistant", 
            "content": response["text"]
        })
        
        return response
    
    async def _openai_complete(self, messages: List[dict]) -> dict:
        tools = [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": info["description"],
                    "parameters": {"type": "object", "properties": {}}
                }
            }
            for name, info in self.actions.items()
        ] if self.actions else None
        
        async with aiohttp.ClientSession() as session:
            payload = {
                "model": self.config.model,
                "messages": messages,
                "temperature": 0.7
            }
            if tools:
                payload["tools"] = tools
            
            async with session.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json=payload
            ) as response:
                data = await response.json()
                
                choice = data.get("choices", [{}])[0]
                message = choice.get("message", {})
                
                result = {"text": message.get("content", ""), "action": None}
                
                if message.get("tool_calls"):
                    tool_call = message["tool_calls"][0]
                    result["action"] = tool_call["function"]["name"]
                
                return result
    
    async def _anthropic_complete(self, messages: List[dict]) -> dict:
        system = messages[0]["content"]
        chat_messages = messages[1:]
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": self.api_key,
                    "Content-Type": "application/json",
                    "anthropic-version": "2023-06-01"
                },
                json={
                    "model": self.config.model,
                    "system": system,
                    "messages": chat_messages,
                    "max_tokens": 1024
                }
            ) as response:
                data = await response.json()
                content = data.get("content", [{}])[0]
                return {"text": content.get("text", ""), "action": None}
    
    def end_call(self, call_id: str):
        """Clean up conversation"""
        if call_id in self.conversations:
            del self.conversations[call_id]


# ============= CALL HANDLER =============

@dataclass
class Call:
    id: str
    from_number: str
    to_number: str
    started_at: str
    transcript: List[dict] = field(default_factory=list)
    status: str = "active"
    
    def add_exchange(self, role: str, text: str):
        self.transcript.append({
            "role": role,
            "text": text,
            "timestamp": datetime.utcnow().isoformat()
        })


class PhoneSystem:
    """Main phone system controller"""
    
    def __init__(self, config: PhoneConfig = None):
        self.config = config or PhoneConfig()
        self.stt = SpeechToText()
        self.tts = TextToSpeech(self.config.voice)
        self.ai = ConversationAI(self.config.ai, self.config.business)
        self.calls: Dict[str, Call] = {}
        
        if TWILIO_AVAILABLE and self.config.twilio_account_sid:
            self.twilio = TwilioClient(
                self.config.twilio_account_sid,
                self.config.twilio_auth_token
            )
        else:
            self.twilio = None
    
    def action(self, name: str, description: str = ""):
        """Decorator to register an action"""
        def decorator(func):
            self.ai.register_action(name, description or func.__doc__ or name, func)
            return func
        return decorator
    
    async def handle_incoming(self, from_number: str, to_number: str) -> tuple:
        """Handle new incoming call"""
        call_id = hashlib.sha256(
            f"{from_number}{datetime.utcnow().isoformat()}".encode()
        ).hexdigest()[:16]
        
        call = Call(
            id=call_id,
            from_number=from_number,
            to_number=to_number,
            started_at=datetime.utcnow().isoformat()
        )
        self.calls[call_id] = call
        
        # Generate greeting
        greeting = f"Hello, thank you for calling {self.config.business.name}. How can I help you today?"
        call.add_exchange("assistant", greeting)
        
        return call_id, greeting
    
    async def handle_speech(self, call_id: str, audio_data: bytes) -> str:
        """Process caller speech and generate response"""
        if call_id not in self.calls:
            return "I'm sorry, there was an error with your call."
        
        call = self.calls[call_id]
        
        # Transcribe
        text = await self.stt.transcribe(audio_data)
        if not text:
            return "I'm sorry, I didn't catch that. Could you please repeat?"
        
        call.add_exchange("user", text)
        
        # Get AI response
        response = await self.ai.respond(call_id, text)
        call.add_exchange("assistant", response["text"])
        
        # Execute action if needed
        if response["action"]:
            action_info = self.ai.actions.get(response["action"])
            if action_info:
                try:
                    await action_info["handler"](call)
                except Exception as e:
                    print(f"Action error: {e}")
        
        return response["text"]
    
    async def end_call(self, call_id: str):
        """End a call"""
        if call_id in self.calls:
            self.calls[call_id].status = "ended"
            self.ai.end_call(call_id)
    
    def get_call_transcript(self, call_id: str) -> List[dict]:
        """Get call transcript"""
        if call_id in self.calls:
            return self.calls[call_id].transcript
        return []
    
    # ============= WEB SERVER =============
    
    def create_app(self) -> web.Application:
        """Create aiohttp web application"""
        app = web.Application()
        app.router.add_post('/voice', self._handle_voice_webhook)
        app.router.add_post('/gather', self._handle_gather_webhook)
        app.router.add_post('/status', self._handle_status_webhook)
        app.router.add_get('/dashboard', self._handle_dashboard)
        app.router.add_get('/api/calls', self._handle_api_calls)
        return app
    
    async def _handle_voice_webhook(self, request: web.Request) -> web.Response:
        """Handle incoming Twilio voice webhook"""
        data = await request.post()
        
        from_number = data.get('From', 'Unknown')
        to_number = data.get('To', 'Unknown')
        
        call_id, greeting = await self.handle_incoming(from_number, to_number)
        
        response = VoiceResponse() if TWILIO_AVAILABLE else None
        
        if response:
            gather = Gather(
                input='speech',
                action=f'/gather?call_id={call_id}',
                speech_timeout='auto',
                language='en-US'
            )
            gather.say(greeting, voice='Polly.Joanna')
            response.append(gather)
            
            return web.Response(text=str(response), content_type='application/xml')
        
        return web.json_response({"call_id": call_id, "greeting": greeting})
    
    async def _handle_gather_webhook(self, request: web.Request) -> web.Response:
        """Handle speech input from caller"""
        data = await request.post()
        call_id = request.query.get('call_id')
        speech_result = data.get('SpeechResult', '')
        
        if not call_id or not speech_result:
            response = VoiceResponse()
            response.say("I'm sorry, I didn't catch that.", voice='Polly.Joanna')
            return web.Response(text=str(response), content_type='application/xml')
        
        # Process with AI (using text directly since Twilio already transcribed)
        if call_id in self.calls:
            self.calls[call_id].add_exchange("user", speech_result)
        
        ai_response = await self.ai.respond(call_id, speech_result)
        
        if call_id in self.calls:
            self.calls[call_id].add_exchange("assistant", ai_response["text"])
        
        response = VoiceResponse()
        
        # Check for goodbye
        if any(word in speech_result.lower() for word in ['goodbye', 'bye', 'thanks', 'thank you']):
            response.say(ai_response["text"], voice='Polly.Joanna')
            response.hangup()
        else:
            gather = Gather(
                input='speech',
                action=f'/gather?call_id={call_id}',
                speech_timeout='auto'
            )
            gather.say(ai_response["text"], voice='Polly.Joanna')
            response.append(gather)
        
        return web.Response(text=str(response), content_type='application/xml')
    
    async def _handle_status_webhook(self, request: web.Request) -> web.Response:
        """Handle call status updates"""
        data = await request.post()
        call_status = data.get('CallStatus')
        
        if call_status == 'completed':
            # Call ended
            pass
        
        return web.Response(text='OK')
    
    async def _handle_dashboard(self, request: web.Request) -> web.Response:
        """Serve dashboard HTML"""
        html = '''
<!DOCTYPE html>
<html>
<head>
    <title>AI Phone Dashboard</title>
    <style>
        body { font-family: system-ui; background: #1a1a2e; color: #eee; padding: 40px; }
        h1 { color: #00d4ff; }
        .card { background: #16213e; padding: 20px; border-radius: 10px; margin: 20px 0; }
        .stat { font-size: 2em; color: #00d4ff; }
    </style>
</head>
<body>
    <h1>📞 AI Phone System</h1>
    <div class="card">
        <h3>Active Calls</h3>
        <div class="stat" id="active-calls">0</div>
    </div>
    <div class="card">
        <h3>Recent Calls</h3>
        <div id="recent-calls"></div>
    </div>
    <script>
        async function refresh() {
            const res = await fetch('/api/calls');
            const data = await res.json();
            document.getElementById('active-calls').textContent = data.active;
        }
        refresh();
        setInterval(refresh, 5000);
    </script>
</body>
</html>
        '''
        return web.Response(text=html, content_type='text/html')
    
    async def _handle_api_calls(self, request: web.Request) -> web.Response:
        """API endpoint for call data"""
        active = sum(1 for c in self.calls.values() if c.status == 'active')
        return web.json_response({
            "active": active,
            "total": len(self.calls)
        })
    
    def run(self, host: str = '0.0.0.0', port: int = 5000):
        """Run the phone system server"""
        print(f"📞 AI Phone System starting on http://{host}:{port}")
        print(f"   Dashboard: http://{host}:{port}/dashboard")
        print(f"   Voice webhook: http://{host}:{port}/voice")
        
        app = self.create_app()
        web.run_app(app, host=host, port=port)


# ============= CLI =============

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='AI Phone System')
    parser.add_argument('command', choices=['run', 'test'])
    parser.add_argument('--port', type=int, default=5000)
    parser.add_argument('--host', default='0.0.0.0')
    
    args = parser.parse_args()
    
    config = PhoneConfig(
        business=BusinessConfig(name="Demo Business", hours="9am-5pm"),
        ai=AIConfig(provider="openai", model="gpt-4")
    )
    
    phone = PhoneSystem(config)
    
    # Register sample actions
    @phone.action("book_appointment", "Book an appointment")
    async def book_appointment(call: Call):
        print(f"📅 Booking appointment for {call.from_number}")
    
    @phone.action("transfer_call", "Transfer to human")
    async def transfer_call(call: Call):
        print(f"🔄 Transferring call {call.id}")
    
    if args.command == 'run':
        phone.run(host=args.host, port=args.port)
    elif args.command == 'test':
        print("🧪 Running in test mode...")


if __name__ == '__main__':
    main()
