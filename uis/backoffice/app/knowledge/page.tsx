"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { BookOpenText, LoaderCircle, MessageCircleQuestion, Send, Square } from "lucide-react";
import { getStoredAccessToken } from "@/lib/auth";

type ChatMessage = { message_id: string; role: "user" | "assistant"; text: string; status: string };
type ChatEvent = { event: string; data?: Record<string, unknown> };

export default function KnowledgePage() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [connected, setConnected] = useState(false);
  const socketRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let disposed = false;
    let socket: WebSocket | null = null;
    let retry = 0;
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined;
    async function connect() {
      try {
        const token = getStoredAccessToken();
        if (!token) throw new Error("Inicia sesión para continuar.");
        let sessionId = sessionStorage.getItem("nexova:chat-session") || "";
        if (!sessionId) {
          const response = await fetch("/api/agent/chat-sessions", { method: "POST", headers: { Authorization: `Bearer ${token}` }, cache: "no-store" });
          if (!response.ok) throw new Error("No se pudo iniciar la sesión de chat.");
          const body = await response.json() as { session_id: string };
          sessionId = body.session_id;
          sessionStorage.setItem("nexova:chat-session", sessionId);
        }
        const configuredOrigin = process.env.NEXT_PUBLIC_API_WS_URL;
        const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
        const wsOrigin = configuredOrigin || `${scheme}//${window.location.host}`;
        socket = new WebSocket(`${wsOrigin.replace(/\/$/, "")}/agent/chat/${encodeURIComponent(sessionId)}/ws`);
        socketRef.current = socket;
        socket.onopen = () => { socket?.send(JSON.stringify({ event: "authenticate", token })); };
        socket.onmessage = (message) => {
          const event = JSON.parse(message.data) as ChatEvent;
          const data = event.data || {};
          if (event.event === "session_snapshot" && Array.isArray(data.messages)) {
            retry = 0;
            if (!disposed) setConnected(true);
            setMessages(data.messages as ChatMessage[]);
          }
          if (event.event === "user_message") setMessages((current) => [...current, { message_id: String(data.message_id || crypto.randomUUID()), role: "user", text: String(data.text || ""), status: "completed" }]);
          if (event.event === "token_chunk") {
            const id = String(data.message_id || "");
            setMessages((current) => {
              const existing = current.find((item) => item.message_id === id);
              return existing ? current.map((item) => item.message_id === id ? { ...item, text: item.text + String(data.token || "") } : item) : [...current, { message_id: id, role: "assistant", text: String(data.token || ""), status: "streaming" }];
            });
          }
          if (event.event === "generation_completed") {
            setLoading(false);
            const id = String(data.message_id || "");
            if (data.answer) setMessages((current) => {
              const existing = current.find((item) => item.message_id === id);
              return existing
                ? current.map((item) => item.message_id === id ? { ...item, text: String(data.answer), status: "completed" } : item)
                : [...current, { message_id: id, role: "assistant", text: String(data.answer), status: "completed" }];
            });
          }
          if (event.event === "generation_interrupted") { setLoading(false); setMessages((current) => current.map((item) => item.message_id === data.message_id ? { ...item, status: "interrupted" } : item)); }
          if (event.event === "generation_failed") { setLoading(false); setError(String(data.detail || "Falló la generación.")); }
          if (event.event === "error") setError(String(data.detail || "Error de chat."));
        };
        socket.onclose = (event) => {
          if (disposed) return;
          setConnected(false);
          if (event.code === 4401 || event.code === 4404) {
            setError(event.code === 4401 ? "Inicia sesión de nuevo para continuar." : "La sesión de chat no está disponible.");
            return;
          }
          reconnectTimer = setTimeout(() => { void connect(); }, Math.min(1000 * (2 ** retry++), 15000));
        };
        socket.onerror = () => { if (!disposed) setError("Se perdió la conexión del chat."); };
      } catch (cause) { if (!disposed) setError(cause instanceof Error ? cause.message : "No se pudo conectar."); }
    }
    void connect();
    return () => { disposed = true; if (reconnectTimer) clearTimeout(reconnectTimer); socket?.close(); socketRef.current = null; };
  }, []);

  function sendMessage(text: string) {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) { setError("El chat no está conectado."); return; }
    setError(""); setLoading(true);
    socket.send(JSON.stringify({ event: "user_message", data: { text } }));
  }

  function submitQuestion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = question.trim();
    if (!text || !connected) return;
    if (loading) socketRef.current?.send(JSON.stringify({ event: "interrupt_requested", data: { new_input: text } }));
    else sendMessage(text);
    setQuestion("");
  }

  function interrupt() {
    if (socketRef.current?.readyState === WebSocket.OPEN) socketRef.current.send(JSON.stringify({ event: "interrupt_requested", data: {} }));
  }

  return (
    <main className="shell knowledge-page">
      <section className="hero knowledge-hero">
        <p className="badge"><BookOpenText size={15} aria-hidden="true" /> Asistente comercial Nexova</p>
        <h1>Respuestas para tus conversaciones</h1>
        <p>Consulta servicios, tarifas y procesos. Las respuestas se basan en la base de conocimiento de Nexova.</p>
      </section>

      <section className="panel knowledge-panel" aria-labelledby="knowledge-heading">
        <div className="knowledge-panel-heading">
          <span className="knowledge-heading-icon"><MessageCircleQuestion size={20} aria-hidden="true" /></span>
          <div>
            <h2 id="knowledge-heading">¿Qué necesitas saber?</h2>
            <p>{connected ? "Chat conectado: las respuestas llegan en tiempo real." : "Conectando con el asistente…"}</p>
          </div>
        </div>

        <form className="knowledge-form" onSubmit={submitQuestion}>
          <label htmlFor="knowledge-question">Tu pregunta</label>
          <textarea
            id="knowledge-question"
            name="question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Por ejemplo: ¿Cuál es la tarifa de headhunting y qué incluye?"
            maxLength={4000}
            rows={4}
            required
            disabled={!connected}
          />
          <div className="knowledge-form-footer">
            <span>{question.length}/4000</span>
            <button className="knowledge-submit" type="submit" disabled={!connected || !question.trim()}>
              {loading ? <>Enviar e detener <Send size={16} aria-hidden="true" /></> : <>Enviar <Send size={16} aria-hidden="true" /></>}
            </button>
            {loading && <button type="button" onClick={interrupt} aria-label="Interrumpir generación"><Square size={16} /></button>}
          </div>
        </form>

        {loading && <p className="knowledge-loading" role="status" aria-live="polite"><LoaderCircle size={17} className="knowledge-spinner" aria-hidden="true" /> Generando respuesta…</p>}
        {messages.length > 0 && <section className="knowledge-answer" aria-live="polite">{messages.map((message) => <p key={message.message_id}><strong>{message.role === "user" ? "Tú" : "Asistente"}{message.status === "interrupted" ? " · interrumpido" : ""}:</strong> {message.text}</p>)}</section>}
        {error && <div className="knowledge-error" role="alert"><strong>No se pudo completar la consulta.</strong><span>{error}</span></div>}
      </section>
      <p className="knowledge-disclaimer">La respuesta es una ayuda para preparar la conversación. Confirma cualquier condición comercial con la documentación vigente.</p>
    </main>
  );
}
