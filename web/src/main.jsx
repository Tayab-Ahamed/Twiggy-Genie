import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const starterPrompts = [
  "Find a vegetarian meal under ₹300. Show me options only.",
  "I want something spicy from a South Indian restaurant.",
  "Find a dish without dairy and show me choices.",
];

async function api(path, options) {
  options = options || {};
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options, {
    headers: Object.assign({ "Content-Type": "application/json" }, options.headers || {}),
  }));
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed (" + response.status + ")");
  return data;
}

function renderInline(text, keyPrefix) {
  const tokenPattern = /(\*\*[^*]+\*\*|__[^_]+__|`[^`]+`|\*[^*]+\*|_[^_]+_)/g;
  return text.split(tokenPattern).map((part, index) => {
    const key = keyPrefix + "-" + index;
    if ((part.startsWith("**") && part.endsWith("**")) || (part.startsWith("__") && part.endsWith("__"))) {
      return <strong key={key}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith("`") && part.endsWith("`")) return <code key={key}>{part.slice(1, -1)}</code>;
    if ((part.startsWith("*") && part.endsWith("*")) || (part.startsWith("_") && part.endsWith("_"))) {
      return <em key={key}>{part.slice(1, -1)}</em>;
    }
    return part;
  });
}

function MessageText({ text }) {
  const blocks = [];
  let paragraph = [];
  let list = null;
  const flushParagraph = () => {
    if (paragraph.length) {
      const key = "p-" + blocks.length;
      blocks.push(<p key={key}>{renderInline(paragraph.join(" "), key)}</p>);
      paragraph = [];
    }
  };
  const flushList = () => {
    if (list) {
      const List = list.ordered ? "ol" : "ul";
      const key = "list-" + blocks.length;
      blocks.push(<List key={key}>{list.items.map((item, index) => <li key={key + "-" + index}>{renderInline(item, key + "-" + index)}</li>)}</List>);
      list = null;
    }
  };

  text.split("\n").forEach((line) => {
    const match = line.match(/^\s*(?:(- |\* |\+ )|(\d+[.)]\s+))(.+)$/);
    if (match) {
      flushParagraph();
      const ordered = Boolean(match[2]);
      if (list && list.ordered !== ordered) flushList();
      if (!list) list = { ordered, items: [] };
      list.items.push(match[3]);
      return;
    }
    flushList();
    if (!line.trim()) flushParagraph();
    else paragraph.push(line.trim());
  });
  flushList();
  flushParagraph();
  return <div className="formatted-message">{blocks}</div>;
}

function App() {
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [city, setCity] = useState("Bengaluru");
  const [diet, setDiet] = useState("veg");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState([]);
  const [conversation, setConversation] = useState(null);
  const [draft, setDraft] = useState("");
  const [cart, setCart] = useState({ items: [], total: 0 });
  const [orders, setOrders] = useState([]);
  const [streamState, setStreamState] = useState("");
  const bottom = useRef(null);
  const composer = useRef(null);

  async function refresh() {
    const result = await Promise.all([api("/api/cart"), api("/api/orders")]);
    setCart(result[0]);
    setOrders(result[1].orders || []);
  }

  useEffect(() => {
    api("/api/auth/profile")
      .then((data) => { setUser(data.user); refresh().catch(() => {}); })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (bottom.current) bottom.current.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  async function authenticate(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const body = mode === "login"
        ? { email, password }
        : { email, password, city, diet, allergens: [], budget: 500 };
      const result = await api(mode === "login" ? "/api/auth/login" : "/api/auth/signup", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setUser(result.user);
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function send(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    setError("");
    setBusy(true);
    setStreamState("Checking your request");
    setMessages((list) => list.concat([
      { role: "user", text },
      { role: "assistant", text: "", trace: [] },
    ]));
    try {
      const response = await fetch("/api/chat/stream", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, conversation_id: conversation }),
      });
      if (!response.ok || !response.body) throw new Error("Chat request failed (" + response.status + ")");
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";
        for (const frame of frames) {
          const type = (frame.match(/^event: (.+)$/m) || [])[1];
          const raw = (frame.match(/^data: (.+)$/m) || [])[1];
          if (!raw) continue;
          const data = JSON.parse(raw);
          if (type === "meta") setConversation(data.conversation_id);
          if (type === "delta") setMessages((list) => list.map((item, index) => (
            index === list.length - 1 ? Object.assign({}, item, { text: item.text + data.text }) : item
          )));
          if (type === "done") setMessages((list) => list.map((item, index) => (
            index === list.length - 1 ? Object.assign({}, item, { trace: data.tool_trace }) : item
          )));
          if (type === "error") throw new Error(data.message);
        }
      }
      await refresh();
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
      setMessages((list) => list.map((item, index) => (
        index === list.length - 1 && !item.text
          ? Object.assign({}, item, { text: "I couldn't complete that just now. Please try again." })
          : item
      )));
    } finally {
      setStreamState("");
      setBusy(false);
      composer.current?.focus();
    }
  }

  async function signOut() {
    try {
      await api("/api/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
      setMessages([]);
      setConversation(null);
      setCart({ items: [], total: 0 });
      setOrders([]);
    }
  }

  function listenOrder(id) {
    const stream = new EventSource("/api/orders/" + id + "/events");
    stream.addEventListener("status", (event) => {
      const order = JSON.parse(event.data);
      setOrders((list) => list.map((item) => item.id === order.id ? order : item));
      if (order.status === "DELIVERED" || order.status === "CANCELLED") stream.close();
    });
    stream.onerror = () => stream.close();
  }

  function usePrompt(prompt) {
    setDraft(prompt);
    composer.current?.focus();
  }

  if (!user) return <main className="auth-page">
    <div className="auth-layout">
      <section className="auth-story" aria-labelledby="auth-story-title">
        <Brand />
        <div className="auth-story-copy">
          <p className="eyebrow">A BETTER KIND OF TAKEAWAY</p>
          <h1 id="auth-story-title">Good food,<br /><span>your way.</span></h1>
          <p>Tell Twiggy what matters. Every dish is checked against your diet and allergies before it reaches your cart.</p>
        </div>
        <figure className="food-photo">
          <img
            src="https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=1400&q=85"
            alt="South Indian dosa served with sambar and chutneys"
            fetchPriority="high"
          />
          <figcaption>A table worth lingering over.</figcaption>
        </figure>
      </section>

      <section className="auth-panel" aria-labelledby="auth-title">
        <div className="auth-panel-head">
          <span className="status-mark" aria-hidden="true"><span /></span>
          <span>Your next good meal starts here</span>
        </div>
        <h2 id="auth-title">{mode === "login" ? "Welcome back" : "Make it yours"}</h2>
        <p className="auth-intro">{mode === "login" ? "Sign in to pick up where you left off." : "A few details, then tell us what sounds good."}</p>
        <form onSubmit={authenticate} className="auth-form">
          <label htmlFor="email">Email address</label>
          <input id="email" name="email" type="email" autoComplete="email" value={email}
            onChange={(event) => setEmail(event.target.value)} required />
          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password"
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required />
          {mode === "signup" && <div className="profile-fields">
            <label htmlFor="city">Your city</label>
            <label htmlFor="diet">How you eat</label>
            <select id="city" name="city" value={city} onChange={(event) => setCity(event.target.value)}>
              {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((item) => <option key={item}>{item}</option>)}
            </select>
            <select id="diet" name="diet" value={diet} onChange={(event) => setDiet(event.target.value)}>
              {["veg", "jain", "eggetarian", "nonveg"].map((item) => <option key={item}>{item}</option>)}
            </select>
          </div>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" type="submit" disabled={busy} aria-busy={busy}>
            {busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>
        <button className="text-button" type="button" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
          {mode === "login" ? "New to Twiggy? Create an account" : "Already have an account? Sign in"}
        </button>
        <p className="auth-privacy">Your password is protected. Your food preferences stay private.</p>
      </section>
    </div>
  </main>;

  return <div className="app-shell">
    <a className="skip-link" href="#conversation">Skip to conversation</a>
    <header className="topbar">
      <div className="brand-area"><Brand /><span className="brand-note">A little more thought in every order.</span></div>
      <div className="header-user">
        <span className="location-pill"><span className="location-dot" aria-hidden="true" />{user.city}</span>
        <button className="account-button" type="button" onClick={signOut} title="Sign out" aria-label="Sign out">
          <span className="avatar" aria-hidden="true">{user.email.charAt(0).toUpperCase()}</span>
          <span className="account-label">Sign out</span>
        </button>
      </div>
    </header>

    <main className="workspace">
      <section className="chat-column" id="conversation" aria-labelledby="conversation-title">
        <div className="welcome">
          <p className="eyebrow">A GOOD MEAL, WITHOUT THE GUESSWORK</p>
          <h1 id="conversation-title">What sounds good<br /><span>today?</span></h1>
          <p className="subtle">Tell me what you’re in the mood for. I’ll keep your <strong>{user.diet}</strong> preferences in view.</p>
        </div>

        {messages.length === 0 && <section className="starter" aria-label="Suggested requests">
          <div className="starter-heading"><span className="starter-rule" aria-hidden="true" /><p>Need a place to start?</p></div>
          <div className="prompt-list">
            {starterPrompts.map((prompt, index) => <button className="prompt-card" type="button" key={prompt} onClick={() => usePrompt(prompt)}>
              <span className="prompt-number">0{index + 1}</span><span>{prompt}</span><span className="prompt-arrow" aria-hidden="true">↗</span>
            </button>)}
          </div>
        </section>}

        <div className="messages" role="log" aria-live="polite" aria-relevant="additions text" aria-label="Conversation with Genie">
          {messages.map((message, index) => <article key={index} className={"message " + message.role}>
            <div className="message-avatar" aria-hidden="true">{message.role === "user" ? user.email.charAt(0).toUpperCase() : <span className="genie-mark">t</span>}</div>
            <div className="message-content">
              <div className="message-label">{message.role === "user" ? "You" : "Twiggy"}</div>
              <div className="message-body">{message.text
                ? message.role === "assistant" ? <MessageText text={message.text} /> : message.text
                : (busy ? "Putting together a few options…" : "")}</div>
              {message.trace?.length > 0 && <details className="trace">
                <summary>What I checked <span>{message.trace.length} steps</span></summary>
                <div className="trace-items">{message.trace.map((tool, toolIndex) => <code key={tool + toolIndex}>{tool.replaceAll("_", " ")}</code>)}</div>
              </details>}
            </div>
          </article>)}
          <div ref={bottom} />
        </div>

        {streamState && <div className="thinking" role="status"><span className="pulse" aria-hidden="true" />{streamState}</div>}
        {error && <p className="error inline-error" role="alert">{error}</p>}
        <form className="composer" onSubmit={send}>
          <label className="sr-only" htmlFor="message-input">Message Twiggy</label>
          <textarea id="message-input" ref={composer} placeholder="Tell me what you’re craving…" rows="1" value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(event); } }} />
          <button aria-label="Send message" className="send-button" type="submit" disabled={busy || !draft.trim()}>
            <span aria-hidden="true">↑</span>
          </button>
        </form>
        <p className="privacy-note">Twiggy checks each dish before it can be added to your cart.</p>
      </section>

      <aside className="side-column" aria-label="Your order and recent orders">
        <section className="cart-section" aria-labelledby="cart-title">
          <div className="side-heading">
            <div><p className="eyebrow">THE GOOD PART</p><h2 id="cart-title">Your cart <span>{cart.items.length}</span></h2></div>
            <button className="refresh" type="button" onClick={() => refresh().catch((err) => setError(err.message))} aria-label="Refresh cart and orders">↻</button>
          </div>
          {cart.items.length ? <>
            <div className="cart-items">{cart.items.map((item) => <div className="cart-item" key={item.dish_id}>
              <span className="dish-mark" aria-hidden="true" />
              <div className="dish-info"><b>{item.name}</b><small>Qty {item.quantity} · ₹{item.unit_price} each</small></div>
              <strong>₹{item.line_total}</strong>
            </div>)}</div>
            <div className="cart-total"><span>Subtotal</span><b>₹{cart.total}</b></div>
            {cart.budget_warning && <p className="budget-note" role="status">{cart.budget_warning}</p>}
            <p className="checkout-note">Ask Twiggy to preview your order when you’re ready.</p>
          </> : <div className="empty-cart">
            <span className="empty-plate" aria-hidden="true"><span /></span>
            <b>A good meal starts with a craving</b>
            <p>When you choose a dish, it’ll be waiting here.</p>
          </div>}
        </section>

        <section className="orders-section" aria-labelledby="orders-title">
          <div className="side-heading order-heading"><div><p className="eyebrow">KEEP AN EYE ON IT</p><h2 id="orders-title">Recent orders</h2></div></div>
          {orders.length ? <div className="orders">{orders.slice(0, 3).map((order) => <button className="order-row" type="button" key={order.id} onClick={() => listenOrder(order.id)}>
            <span className={"status-dot " + order.status.toLowerCase()} aria-hidden="true" />
            <span className="order-copy"><b>{order.restaurant}</b><small>{order.status.replaceAll("_", " ")} · ₹{order.total}</small></span>
            <span className="order-arrow" aria-hidden="true">↗</span>
          </button>)}</div> : <p className="no-orders">Your orders will show up here once you place one.</p>}
        </section>

        <div className="safety-card"><span className="safety-mark" aria-hidden="true" /><p><b>Made to fit you</b><br />Your <strong>{user.diet}</strong> profile is checked against every dish.</p></div>
      </aside>
    </main>

    <footer className="footer"><span>TWIGGY GENIE</span><span>Thoughtful food, one order at a time.</span></footer>
  </div>;
}

function Brand() {
  return <a className="brand" href="/" aria-label="Twiggy Genie home"><span className="brand-mark" aria-hidden="true">t</span><span>twiggy<span className="brand-light"> genie</span></span></a>;
}

createRoot(document.getElementById("root")).render(<App />);
