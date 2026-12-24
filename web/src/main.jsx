import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

async function api(path, options) {
  options = options || {};
  var response = await fetch(path, Object.assign({ credentials: "same-origin" }, options, {
    headers: Object.assign({ "Content-Type": "application/json" }, options.headers || {})
  }));
  var data = await response.json().catch(function () { return {}; });
  if (!response.ok) throw new Error(data.detail || "Request failed (" + response.status + ")");
  return data;
}

function App() {
  var [user, setUser] = useState(null), [mode, setMode] = useState("login");
  var [email, setEmail] = useState(""), [password, setPassword] = useState("");
  var [city, setCity] = useState("Bengaluru"), [diet, setDiet] = useState("veg");
  var [error, setError] = useState(""), [busy, setBusy] = useState(false);
  var [messages, setMessages] = useState([]), [conversation, setConversation] = useState(null);
  var [draft, setDraft] = useState(""), [cart, setCart] = useState({ items: [], total: 0 });
  var [orders, setOrders] = useState([]), [streamState, setStreamState] = useState("");
  var bottom = useRef(null);

  async function refresh() {
    var result = await Promise.all([api("/api/cart"), api("/api/orders")]);
    setCart(result[0]); setOrders(result[1].orders || []);
  }
  useEffect(function () {
    api("/api/auth/profile").then(function (data) { setUser(data.user); refresh().catch(function () {}); }).catch(function () {});
  }, []);
  useEffect(function () { if (bottom.current) bottom.current.scrollIntoView({ behavior: "smooth" }); }, [messages]);

  async function authenticate(event) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      var body = mode === "login" ? { email: email, password: password } :
        { email: email, password: password, city: city, diet: diet, allergens: [], budget: 500 };
      var result = await api(mode === "login" ? "/api/auth/login" : "/api/auth/signup",
        { method: "POST", body: JSON.stringify(body) });
      setUser(result.user); await refresh();
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  }

  async function send(event) {
    event.preventDefault(); var text = draft.trim();
    if (!text || busy) return;
    setDraft(""); setError(""); setBusy(true); setStreamState("Genie is checking your request…");
    setMessages(function (list) { return list.concat([{ role: "user", text: text }, { role: "assistant", text: "", trace: [] }]); });
    try {
      var response = await fetch("/api/chat/stream", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, conversation_id: conversation }) });
      if (!response.ok || !response.body) throw new Error("Chat request failed (" + response.status + ")");
      var reader = response.body.getReader(), decoder = new TextDecoder(), buffer = "";
      while (true) {
        var chunk = await reader.read(); if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        var frames = buffer.split("\n\n"); buffer = frames.pop() || "";
        frames.forEach(function (frame) {
          var type = (frame.match(/^event: (.+)$/m) || [])[1];
          var raw = (frame.match(/^data: (.+)$/m) || [])[1]; if (!raw) return;
          var data = JSON.parse(raw);
          if (type === "meta") setConversation(data.conversation_id);
          if (type === "delta") setMessages(function (list) { return list.map(function (item, i) {
            return i === list.length - 1 ? Object.assign({}, item, { text: item.text + data.text }) : item;
          }); });
          if (type === "done") setMessages(function (list) { return list.map(function (item, i) {
            return i === list.length - 1 ? Object.assign({}, item, { trace: data.tool_trace }) : item;
          }); });
          if (type === "error") throw new Error(data.message);
        });
      }
      await refresh(); setStreamState("");
    } catch (err) { setError(err.message); setStreamState(""); }
    finally { setBusy(false); }
  }

  async function signOut() {
    await api("/api/auth/logout", { method: "POST" }); setUser(null); setMessages([]); setConversation(null);
  }
  function listenOrder(id) {
    var stream = new EventSource("/api/orders/" + id + "/events");
    stream.addEventListener("status", function (event) {
      var order = JSON.parse(event.data);
      setOrders(function (list) { return list.map(function (item) { return item.id === order.id ? order : item; }); });
      if (order.status === "DELIVERED" || order.status === "CANCELLED") stream.close();
    });
    stream.onerror = function () { stream.close(); };
  }

  if (!user) return <main className="auth-shell"><section className="auth-card">
    <Brand /><p className="eyebrow">A CALMER WAY TO ORDER</p>
    <h1>{mode === "login" ? "Welcome back." : "Make it yours."}</h1>
    <p className="subtle">Tell Genie what sounds good. Your dietary rules stay in the way of unsafe orders.</p>
    <form onSubmit={authenticate} className="auth-form">
      <label>Email<input type="email" autoComplete="email" value={email} onChange={function (e) { setEmail(e.target.value); }} required /></label>
      <label>Password<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={function (e) { setPassword(e.target.value); }} minLength={8} required /></label>
      {mode === "signup" && <div className="profile-fields">
        <label>City<select value={city} onChange={function (e) { setCity(e.target.value); }}>
          {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map(function (x) { return <option key={x}>{x}</option>; })}
        </select></label>
        <label>Diet<select value={diet} onChange={function (e) { setDiet(e.target.value); }}>
          {["veg", "jain", "eggetarian", "nonveg"].map(function (x) { return <option key={x}>{x}</option>; })}
        </select></label>
      </div>}
      {error && <p className="error">{error}</p>}
      <button className="primary" disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}</button>
    </form>
    <button className="text-button" onClick={function () { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
      {mode === "login" ? "New here? Create an account" : "Already have an account? Sign in"}
    </button>
  </section><p className="auth-foot">Thoughtful food, with the details looked after.</p></main>;

  return <div className="app-shell">
    <header className="topbar"><Brand /><div className="header-user"><span className="location-pill">⌖ {user.city}</span>
      <button className="avatar" title={user.email} onClick={signOut}>{user.email.charAt(0).toUpperCase()}</button></div></header>
    <main className="workspace"><section className="chat-column">
      <div className="welcome"><p className="eyebrow">YOUR TABLE, YOUR RULES</p>
        <h1>What are we<br /><em>in the mood for?</em></h1><p className="subtle">I’ll find something good around {user.city}.</p></div>
      <div className="messages">
        {messages.length === 0 && <div className="starter"><span className="spark">✳</span><div><b>Start with a craving</b><p>“Something spicy and vegetarian under ₹300”</p></div></div>}
        {messages.map(function (message, index) { return <article key={index} className={"message " + message.role}>
          <div className="message-label">{message.role === "user" ? "YOU" : "GENIE"}</div>
          <div className="message-body">{message.text}
            {message.trace && message.trace.length > 0 && <div className="trace"><span>TOOLS USED</span>
              {message.trace.map(function (tool, i) { return <code key={tool + i}>{tool}</code>; })}</div>}
          </div>
        </article>; })}<div ref={bottom} />
      </div>
      {streamState && <div className="thinking"><span className="pulse" />{streamState}</div>}
      {error && <p className="error inline-error">{error}</p>}
      <form className="composer" onSubmit={send}>
        <textarea aria-label="Message Genie" placeholder="Tell Genie what you’re craving…" rows="1" value={draft}
          onChange={function (e) { setDraft(e.target.value); }}
          onKeyDown={function (e) { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(e); } }} />
        <button aria-label="Send message" className="send-button" disabled={busy || !draft.trim()}>↑</button>
      </form><p className="privacy-note">Your diet and allergy rules are checked before anything reaches your cart.</p>
    </section><aside className="side-column">
      <div className="side-heading"><div><p className="eyebrow">YOUR ORDER</p><h2>Cart <span>{cart.items.length}</span></h2></div>
        <button className="refresh" onClick={function () { refresh().catch(function (e) { setError(e.message); }); }}>↻</button></div>
      {cart.items.length ? <><div className="cart-items">{cart.items.map(function (item) { return <div className="cart-item" key={item.dish_id}>
        <div className="dish-icon">✦</div><div className="dish-info"><b>{item.name}</b><small>Qty {item.quantity} · ₹{item.unit_price} each</small></div>
        <strong>₹{item.line_total}</strong></div>; })}</div>
        <div className="cart-total"><span>Subtotal</span><b>₹{cart.total}</b></div>
        {cart.budget_warning && <p className="budget-note">{cart.budget_warning}</p>}</> :
        <div className="empty-cart"><div className="empty-icon">＋</div><b>Your cart is waiting</b><p>Ask Genie to find something you’ll love.</p></div>}
      <div className="side-divider" /><div className="side-heading order-heading"><div><p className="eyebrow">ON THE WAY</p><h2>Recent orders</h2></div></div>
      {orders.length ? <div className="orders">{orders.slice(0, 3).map(function (order) { return <button className="order-row" key={order.id} onClick={function () { listenOrder(order.id); }}>
        <span className={"status-dot " + order.status.toLowerCase()} /><span><b>{order.restaurant}</b><small>{order.status.replaceAll("_", " ")} · ₹{order.total}</small></span>
        <span className="order-arrow">↗</span></button>; })}</div> : <p className="no-orders">Your placed orders will appear here.</p>}
      <div className="safety-card"><span>✳</span><p><b>Safety comes first</b><br />Every item is checked against your <strong>{user.diet}</strong> profile before it can be added.</p></div>
    </aside></main><footer className="footer"><span>TWIGGY GENIE</span><span>Made for the meal you have in mind.</span></footer>
  </div>;
}

function Brand() { return <div className="brand"><span className="brand-mark">t</span><span>twiggy<span className="brand-light"> genie</span></span></div>; }
createRoot(document.getElementById("root")).render(<App />);
