import { useCallback, useEffect, useRef, useState } from "react";
import { apiPost, errorMessage } from "../lib/api";
import { toHistory } from "../lib/chat";
import { money, SITE_NAME } from "../lib/format";
import { ShoeImage } from "./primitives";

const STARTERS = [
  "Marathon shoe under $120",
  "Wide-feet daily trainer",
  "Is now a good time to buy the Clifton?",
  "Best trail deal this week",
];
const GREETING = {
  role: "assistant",
  text: `Hi! I'm the ${SITE_NAME} shoe finder. Tell me how you run (distance, terrain, foot shape, budget) and I'll dig through live prices and Reddit reviews for you.`,
  shoes: [],
};

function ChatShoes({ shoes, onOpenShoe }) {
  if (!shoes?.length) return null;
  return (
    <div className="chat-shoes">
      {shoes.map((shoe) => (
        <button key={shoe.model} className="chat-shoe" onClick={() => onOpenShoe(shoe)}>
          <ShoeImage src={shoe.image} alt={shoe.model} width={64} height={44} />
          <span className="chat-shoe-name">{shoe.model}</span>
          <span className="chat-shoe-price">{money(shoe.best_price)}</span>
        </button>
      ))}
    </div>
  );
}

export default function ChatPanel({ onClose, onOpenShoe, seed }) {
  const [messages, setMessages] = useState([GREETING]);
  const [input, setInput] = useState("");
  const [thinking, setThinking] = useState(false);
  const endRef = useRef(null);
  const seededRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, thinking]);

  const send = useCallback(async (raw) => {
    const text = raw.trim();
    if (!text || thinking) return;
    const history = toHistory(messages);
    setMessages((prev) => [...prev, { role: "user", text, shoes: [] }]);
    setInput("");
    setThinking(true);
    try {
      const data = await apiPost("/chat", { message: text.slice(0, 500), history });
      setMessages((prev) => [...prev, { role: "assistant", text: data.response, shoes: data.shoes || [] }]);
    } catch (err) {
      setMessages((prev) => [...prev, { role: "assistant", text: errorMessage(err), shoes: [], error: true }]);
    } finally {
      setThinking(false);
    }
  }, [messages, thinking]);

  useEffect(() => {
    if (seed && seededRef.current !== seed) {
      seededRef.current = seed;
      send(seed);
    }
  }, [seed, send]);

  return (
    <section className="chat-panel" aria-label="AI shoe finder">
      <div className="chat-panel-header">
        <span>Shoe finder</span>
        <button onClick={onClose} aria-label="Close chat">×</button>
      </div>
      <div className="chat-messages" aria-live="polite">
        {messages.map((msg, i) => (
          <div key={i} className={`chat-message chat-message--${msg.role}`}>
            {msg.text}
            {msg.role === "assistant" && <ChatShoes shoes={msg.shoes} onOpenShoe={onOpenShoe} />}
          </div>
        ))}
        {messages.length === 1 && (
          <div className="chat-starters">
            {STARTERS.map((starter) => (
              <button key={starter} className="suggestion-chip" onClick={() => send(starter)}>{starter}</button>
            ))}
          </div>
        )}
        {thinking && <div className="chat-message chat-message--thinking">Checking prices and reviews…</div>}
        <div ref={endRef} />
      </div>
      <form className="chat-input-row" onSubmit={(e) => { e.preventDefault(); send(input); }}>
        <input className="chat-input" type="text" maxLength={500} placeholder="e.g. stability shoe for wide feet under $130"
          value={input} onChange={(e) => setInput(e.target.value)} disabled={thinking} aria-label="Message" />
        <button className="chat-send-btn" type="submit" disabled={thinking || !input.trim()}>Send</button>
      </form>
    </section>
  );
}
