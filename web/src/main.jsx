import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { parseMessage } from "./message-format.js";
import "./style.css";

const starterPrompts = [
  { title: "Lunch under ₹300", detail: "See what fits", message: "Find a vegetarian meal under ₹300. Show me options only." },
  { title: "Something spicy", detail: "South Indian favourites", message: "I want something spicy from a South Indian restaurant." },
  { title: "Skip the dairy", detail: "Find a few options", message: "Find a dish without dairy and show me choices." },
];
const dietNames = { veg: "Vegetarian", nonveg: "Non-vegetarian", jain: "Jain", eggetarian: "Eggetarian" };

async function api(path, options) {
  options = options || {};
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options, {
    headers: Object.assign({ "Content-Type": "application/json" }, options.headers || {}),
  }));
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed (" + response.status + ")");
  return data;
}

function MessageText({ text }) {
  const renderTokens = (tokens, keyPrefix) => tokens.map((token, index) => {
    const key = keyPrefix + "-" + index;
    if (token.type === "strong") return <strong key={key}>{token.text}</strong>;
    if (token.type === "em") return <em key={key}>{token.text}</em>;
    if (token.type === "code") return <code key={key}>{token.text}</code>;
    return token.text;
  });
  return <div className="formatted-message">{parseMessage(text).map((block, index) => {
    const key = "block-" + index;
    if (block.type === "paragraph") return <p key={key}>{renderTokens(block.children, key)}</p>;
    if (block.type === "table") return <div key={key} className="message-table" role="region" aria-label="Comparison table" tabIndex={0}>
      <table>
        <thead><tr>{block.headers.map((cell, column) => <th key={column} scope="col">{renderTokens(cell, `${key}-head-${column}`)}</th>)}</tr></thead>
        <tbody>{block.rows.map((row, rowIndex) => <tr key={rowIndex}>
          {row.map((cell, column) => <td key={column}>{renderTokens(cell, `${key}-${rowIndex}-${column}`)}</td>)}
        </tr>)}</tbody>
      </table>
    </div>;
    const List = block.type === "ordered-list" ? "ol" : "ul";
    return <List key={key}>{block.items.map((item, itemIndex) => <li key={key + "-" + itemIndex}>{renderTokens(item, key + "-" + itemIndex)}</li>)}</List>;
  })}</div>;
}

function App() {
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState("signup");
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
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState("");
  const bottom = useRef(null);
  const composer = useRef(null);
  const orderStreams = useRef(new Map());
  const orderStatuses = useRef(new Map());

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
    window.scrollTo(0, 0);
  }, [user]);

  useEffect(() => {
    if (bottom.current) bottom.current.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  useEffect(() => {
    if (!user) return;
    orders.filter((order) => !["DELIVERED", "CANCELLED"].includes(order.status)).forEach((order) => listenOrder(order.id));
  }, [orders, user]);

  useEffect(() => () => orderStreams.current.forEach((stream) => stream.close()), []);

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

  async function send(event, message = draft) {
    event.preventDefault();
    const text = message.trim();
    if (!text || busy) return;
    if (message === draft) setDraft("");
    setError("");
    setBusy(true);
    setStreamState("Checking your request");
    const responseId = crypto.randomUUID();
    setMessages((list) => list.concat([
      { role: "user", text },
      { id: responseId, role: "assistant", text: "", trace: [] },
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
            item.id === responseId ? Object.assign({}, item, { text: item.text + data.text }) : item
          )));
          if (type === "done") setMessages((list) => list.map((item, index) => (
            item.id === responseId ? Object.assign({}, item, { trace: data.tool_trace }) : item
          )));
          if (type === "tool") {
            setStreamState(data.state === "started" ? data.tool.replaceAll("_", " ") + "…" : "Checking your request");
            if (data.state === "completed") setMessages((list) => list.map((item) => item.id === responseId
              ? { ...item, trace: [...item.trace, data.tool] } : item));
          }
          if (type === "error") throw new Error(data.message);
        }
      }
      await refresh();
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
      setMessages((list) => list.map((item, index) => (
        item.id === responseId && !item.text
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
      orderStreams.current.forEach((stream) => stream.close());
      orderStreams.current.clear();
      orderStatuses.current.clear();
      setUser(null);
      setMessages([]);
      setConversation(null);
      setCart({ items: [], total: 0 });
      setOrders([]);
    }
  }

  function listenOrder(id) {
    if (orderStreams.current.has(id)) return;
    const stream = new EventSource("/api/orders/" + id + "/events");
    orderStreams.current.set(id, stream);
    stream.addEventListener("status", (event) => {
      const order = JSON.parse(event.data);
      const previous = orderStatuses.current.get(id);
      orderStatuses.current.set(id, order.status);
      setOrders((list) => list.map((item) => item.id === order.id ? order : item));
      if (previous && previous !== order.status) setMessages((list) => list.concat({
        role: "assistant", text: `${order.restaurant} · ${order.status.replaceAll("_", " ")}\nOrder ${order.id}`, trace: ["track_order"],
      }));
      if (["DELIVERED", "CANCELLED"].includes(order.status)) {
        stream.close();
        orderStreams.current.delete(id);
      }
    });
    // EventSource reconnects when a finite server stream ends.
  }

  function usePrompt(prompt) {
    setDraft(prompt);
    composer.current?.focus();
  }

  function showAuth(nextMode) {
    setMode(nextMode);
    setError("");
    requestAnimationFrame(() => document.getElementById("email")?.focus());
  }

  function chooseExample(message) {
    setDraft(message);
    showAuth("signup");
  }

  async function saveProfile(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      const result = await api("/api/auth/profile", { method: "PATCH", body: JSON.stringify({
        address: values.get("address").trim(), city: values.get("city"), diet: values.get("diet"),
        allergens: values.get("allergens").split(",").map((value) => value.trim()).filter(Boolean),
        budget: Number(values.get("budget")),
      }) });
      setUser(result.user);
      setEditingProfile(false);
      setProfileMessage("Preferences saved. Review your cart again before ordering.");
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!user) return <main className="auth-page">
    <header className="landing-header">
      <Brand />
      <nav aria-label="Getting started">
        <a href="#how-it-works">How it works</a>
        <button type="button" onClick={() => showAuth(mode === "login" ? "signup" : "login")}>
          {mode === "login" ? "Create account" : "Sign in"}<span aria-hidden="true"> →</span>
        </button>
      </nav>
    </header>
    <div className="auth-layout">
      <section className="auth-story" aria-labelledby="auth-story-title">
        <div className="auth-story-copy">
          <p className="landing-kicker">Food ordering, by conversation</p>
          <h1 id="auth-story-title">Tell us what<br />you’re hungry for.</h1>
          <p>Something spicy? Lunch under ₹300? Twiggy finds dishes for your city, diet and budget. You make the final call.</p>
        </div>
        <figure className="food-photo">
          <img
            src="https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=1400&q=85"
            alt="South Indian dosa served with sambar and chutneys"
            fetchPriority="high"
          />
          <figcaption><span>Dosa, sambar &amp; chutney</span><span>A little lunch inspiration</span></figcaption>
        </figure>
        <div className="landing-examples">
          <p>Try starting with…</p>
          <button type="button" onClick={() => chooseExample("Find a vegetarian lunch under ₹300. Show me options only.")}>
            “A vegetarian lunch under ₹300”<span aria-hidden="true">↗</span>
          </button>
          <button type="button" onClick={() => chooseExample("Find a South Indian meal without dairy. Show me options only.")}>
            “South Indian, without dairy”<span aria-hidden="true">↗</span>
          </button>
        </div>
      </section>

      <section className="auth-panel" aria-labelledby="auth-title">
        <p className="form-kicker">{mode === "login" ? "YOUR TABLE IS READY" : "LET’S FIND YOU SOMETHING GOOD"}</p>
        <h2 id="auth-title">{mode === "login" ? "Welcome back." : "Create your account."}</h2>
        <p className="auth-intro">{mode === "login" ? "Sign in to find your next meal." : "Choose your city and dietary preferences to get started."}</p>
        {draft && <p className="saved-request" role="status">Your request is ready. {mode === "login" ? "Sign in" : "Create an account"} to ask Twiggy.</p>}
        <form onSubmit={authenticate} className="auth-form">
          <label htmlFor="email">Email address</label>
          <input id="email" name="email" type="email" autoComplete="email" value={email}
            onChange={(event) => setEmail(event.target.value)} required />
          <label htmlFor="password">Password</label>
          <input id="password" name="password" type="password"
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} required />
          {mode === "signup" && <div className="profile-fields">
            <div><label htmlFor="city">Your city</label>
            <select id="city" name="city" value={city} onChange={(event) => setCity(event.target.value)}>
              {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((item) => <option key={item}>{item}</option>)}
            </select></div>
            <div><label htmlFor="diet">Dietary preference</label>
            <select id="diet" name="diet" value={diet} onChange={(event) => setDiet(event.target.value)}>
              {Object.entries(dietNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select></div>
          </div>}
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" type="submit" disabled={busy} aria-busy={busy}>
            {busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account"}
          </button>
        </form>
        <button className="text-button" type="button" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
          {mode === "login" ? "New to Twiggy? Create an account" : "Already have an account? Sign in"}
        </button>
        <p className="auth-privacy">Twiggy is a demo. Orders placed here are simulated.</p>
      </section>
    </div>
    <section className="landing-cities" aria-label="Supported cities">
      <p>On the menu in</p>
      <ul>{["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((name) => <li key={name}>{name}</li>)}</ul>
    </section>
    <section id="how-it-works" className="landing-guide" aria-labelledby="guide-title">
      <div className="guide-intro"><h2 id="guide-title">A craving.<br /> A conversation.<br /> Your next meal.</h2><p>Keep the details that matter. Skip the endless menu scrolling.</p></div>
      <dl>
        <div><dt>Tell Twiggy what you fancy</dt><dd>Name a dish, set a budget or ask for ideas. Add any allergies before choosing your food.</dd></div>
        <div><dt>Find a dish that fits</dt><dd>Twiggy checks menus against your dietary preferences and shows you prices and estimated arrival times.</dd></div>
        <div><dt>Review it. Then decide.</dt><dd>Check your cart, delivery address and total. An order is placed only after you confirm.</dd></div>
      </dl>
    </section>
    <footer className="landing-footer"><Brand /><p>Demo kitchen · Simulated orders</p><a href="#email">{mode === "signup" ? "Get started" : "Sign in"} ↑</a></footer>
  </main>;

  return <div className="app-shell">
    <a className="skip-link" href="#conversation">Skip to conversation</a>
    <header className="topbar">
      <div className="brand-area"><Brand /></div>
      <div className="header-user">
        <span className="location-pill"><span className="location-label">Ordering in</span>{user.city}</span>
        <button className="account-button" type="button" onClick={signOut} title="Sign out" aria-label="Sign out">
          <span className="account-label">Sign out</span>
        </button>
      </div>
    </header>

    <main className="workspace">
      <section className={"chat-column" + (messages.length ? " has-conversation" : "")} id="conversation" aria-labelledby="conversation-title">
        <div className="welcome">
          <div className="welcome-copy">
          <p className="eyebrow">Find your next meal</p>
          <h1 id="conversation-title">What sounds<br /> good today?</h1>
          <p className="subtle">A dish, a craving, a budget. Start anywhere.</p>
          </div>
          <figure className="welcome-food">
            <img src="https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&q=85"
              alt="Crisp dosa with chutneys and sambar" width="280" height="260" />
            <figcaption>Dosa, chutney, sambar.<br />A good place to start.</figcaption>
          </figure>
        </div>

        {messages.length === 0 && <section className="starter" aria-label="Suggested requests">
          <div className="prompt-list">
            {starterPrompts.map((prompt) => <button className="prompt-card" type="button" key={prompt.title} onClick={() => usePrompt(prompt.message)}>
              <span><b>{prompt.title}</b><small>{prompt.detail}</small></span><span className="prompt-arrow" aria-hidden="true">→</span>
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
                : (busy ? "Looking through the menus…" : "")}</div>
              {message.trace?.length > 0 && <details className="trace">
                <summary>What I checked <span>{message.trace.length} {message.trace.length === 1 ? "step" : "steps"}</span></summary>
                <div className="trace-items">{message.trace.map((tool, toolIndex) => <code key={tool + toolIndex}>{tool.replaceAll("_", " ")}</code>)}</div>
              </details>}
            </div>
          </article>)}
          <div ref={bottom} />
        </div>

        {streamState && <div className="thinking" role="status"><span className="pulse" aria-hidden="true" />{streamState}</div>}
        {error && <p className="error inline-error" role="alert">{error}</p>}
        <div className="composer-area">
        <form className="composer" onSubmit={send}>
          <label className="sr-only" htmlFor="message-input">Message Twiggy</label>
          <textarea id="message-input" ref={composer} placeholder="Tell me what you’re craving…" rows="1" value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); send(event); } }} />
          <button aria-label="Send message" className="send-button" type="submit" disabled={busy || !draft.trim()}>
            <span aria-hidden="true">↑</span>
          </button>
        </form>
        <p className="privacy-note">You’ll review the total before any order is placed.</p>
        </div>
      </section>

      <aside className="side-column" aria-label="Your order and recent orders">
        <section className="cart-section" aria-labelledby="cart-title">
          <div className="side-heading">
            <div><h2 id="cart-title">Your order <span>{cart.items.length} {cart.items.length === 1 ? "item" : "items"}</span></h2></div>
            <button className="refresh" type="button" onClick={() => refresh().catch((err) => setError(err.message))} aria-label="Refresh cart and orders">↻</button>
          </div>
          {cart.items.length ? <>
            <div className="cart-items">{cart.items.map((item) => <div className="cart-item" key={item.dish_id}>
              <div className="dish-info"><b>{item.name}</b><small>Qty {item.quantity} · ₹{item.unit_price} each</small></div>
              <strong>₹{item.line_total}</strong>
            </div>)}</div>
            <div className="cart-total"><span>Subtotal</span><b>₹{cart.total}</b></div>
            {cart.budget_warning && <p className="budget-note" role="status">{cart.budget_warning}</p>}
            <button className="checkout-review" type="button" disabled={busy}
              onClick={(event) => send(event, "Preview my cart")}>Review order</button>
          </> : <div className="empty-cart">
            <div className="empty-order-mark" aria-hidden="true"><span /><span /><span /></div>
            <b>Your next meal goes here</b>
            <p>Tell Twiggy what sounds good.<br />Review your picks before ordering.</p>
          </div>}
        </section>

        <section className="orders-section" aria-labelledby="orders-title">
          <div className="side-heading order-heading"><h2 id="orders-title">Recent orders</h2></div>
          {orders.length ? <div className="orders">{orders.slice(0, 3).map((order) => <button className="order-row" type="button" key={order.id} disabled={busy}
            onClick={(event) => send(event, "Track order " + order.id)}>
            <span className={"status-dot " + order.status.toLowerCase()} aria-hidden="true" />
            <span className="order-copy"><b>{order.restaurant}</b><small>{order.status.replaceAll("_", " ")} · ₹{order.total}</small></span>
            <span className="order-arrow" aria-hidden="true">↗</span>
          </button>)}</div> : <p className="no-orders">No orders yet.</p>}
        </section>

        <div className="profile-note"><h3>Your preferences</h3><p>{dietNames[user.diet] || user.diet}</p>
          <p className="allergy-note">{user.allergens?.length ? `Avoiding ${user.allergens.join(", ").replaceAll("_", " ")}` : "Tell Twiggy about any allergies before ordering."}</p>
          <p className="allergy-note">{user.address} · Budget ₹{user.budget}</p>
          <button type="button" className="text-button" aria-expanded={editingProfile}
            onClick={() => setEditingProfile(!editingProfile)}> {editingProfile ? "Close preferences" : "Edit preferences & address"}</button>
          {profileMessage && <p role="status">{profileMessage}</p>}
          {editingProfile && <form className="auth-form profile-form" onSubmit={saveProfile}>
            <label htmlFor="profile-address">Delivery address</label>
            <input id="profile-address" name="address" defaultValue={user.address} maxLength={500} required />
            <label htmlFor="profile-city">City</label>
            <select id="profile-city" name="city" defaultValue={user.city}>
              {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map((value) => <option key={value}>{value}</option>)}
            </select>
            <label htmlFor="profile-diet">Dietary preference</label>
            <select id="profile-diet" name="diet" defaultValue={user.diet}>
              {Object.entries(dietNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </select>
            <label htmlFor="profile-allergens">Allergies, separated by commas</label>
            <input id="profile-allergens" name="allergens" defaultValue={user.allergens.join(", ")} placeholder="e.g. peanut, dairy" />
            <label htmlFor="profile-budget">Default budget (₹)</label>
            <input id="profile-budget" name="budget" type="number" min="0" max="1000000" defaultValue={user.budget} required />
            <button className="primary" type="submit" disabled={busy}>Save preferences</button>
          </form>}
        </div>
      </aside>
    </main>

    <footer className="footer"><span>Twiggy Genie</span><span>Demo kitchen · Simulated orders</span></footer>
  </div>;
}

function Brand() {
  return <a className="brand" href="/" aria-label="Twiggy Genie home">twiggy<span className="brand-light">genie</span><span className="brand-period" aria-hidden="true">.</span></a>;
}

createRoot(document.getElementById("root")).render(<App />);
