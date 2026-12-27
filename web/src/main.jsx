import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import AuthView from "./auth-view.jsx";
import OrderPanel from "./order-panel.jsx";
import { api } from "./http.js";
import { readChatStream } from "./chat-stream.js";
import { ApprovalCard, Brand, Icon, MessageText, money, Notice, statuses, toolLabels } from "./ui.jsx";
import "./style.css";

const prompts = [
  { title: "Lunch under ₹300", detail: "See what fits your budget", message: "Find a meal under ₹300 that fits my dietary preferences. Show me options only." },
  { title: "Something spicy", detail: "South Indian favourites", message: "I want something spicy from a South Indian restaurant. Show me options first." },
  { title: "Skip the dairy", detail: "A few dairy-free choices", message: "Find a dish without dairy and show me choices. Do not add anything yet." },
];

function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sessionExpired, setSessionExpired] = useState(false);
  const [messages, setMessages] = useState([]);
  const [conversation, setConversation] = useState(null);
  const [draft, setDraft] = useState("");
  const [cart, setCart] = useState({ items: [], total: 0 });
  const [orders, setOrders] = useState([]);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [approval, setApproval] = useState(null);
  const [streamState, setStreamState] = useState("");
  const [pane, setPane] = useState("chat");
  const [compact, setCompact] = useState(() => window.matchMedia("(max-width: 760px)").matches);
  const [online, setOnline] = useState(navigator.onLine);
  const [unread, setUnread] = useState(false);
  const [editingProfile, setEditingProfile] = useState(false);
  const [profileMessage, setProfileMessage] = useState("");
  const [notice, setNotice] = useState("");
  const composer = useRef(null);
  const messageArea = useRef(null);
  const pinned = useRef(true);
  const userScrollAt = useRef(0);
  const inFlight = useRef(false);
  const orderStreams = useRef(new Map());
  const orderStatuses = useRef(new Map());

  function restoreMessages(data) {
    const restored = data.messages.map((message, at) => ({ ...message, id: `${data.conversation_id}-${at}`, trace: [] }));
    let lastAssistant = -1;
    restored.forEach((message, at) => { if (message.role === "assistant") lastAssistant = at; });
    if (data.approval && lastAssistant >= 0) restored[lastAssistant].approval = data.approval;
    setMessages(restored); setConversation(data.conversation_id);
    setApproval(data.approval && lastAssistant >= 0 ? { messageId: restored[lastAssistant].id, value: data.approval } : null);
    pinned.current = true;
  }

  async function refresh(restore = false) {
    const requests = [api("/api/cart"), api("/api/orders")];
    if (restore) requests.push(api("/api/chat/latest"));
    const [nextCart, nextOrders, history] = await Promise.all(requests);
    setCart(nextCart); setOrders(nextOrders.orders);
    if (history) restoreMessages(history);
  }

  function closeStreams() {
    orderStreams.current.forEach((stream) => stream.close());
    orderStreams.current.clear(); orderStatuses.current.clear();
  }

  function resetSession() {
    closeStreams(); setUser(null); setMessages([]); setConversation(null); setApproval(null);
    setCart({ items: [], total: 0 }); setOrders([]); setEditingProfile(false); setProfileMessage(""); setNotice("");
  }

  function reportError(err) {
    if (err.status === 401 && user) {
      resetSession(); setSessionExpired(true);
      setError("Your session ended. Sign in again to return to your saved cart and conversation.");
    } else setError(err.message || "We couldn't complete that request. Please try again.");
  }

  function begin() {
    if (inFlight.current || !navigator.onLine) return false;
    inFlight.current = true; setBusy(true); setError(""); return true;
  }
  function end() { inFlight.current = false; setBusy(false); }

  useEffect(() => {
    let active = true;
    api("/api/auth/profile").then(async (data) => {
      if (!active) return;
      setUser(data.user);
      try { await refresh(true); } catch (err) { if (active) setError(err.message); }
    }).catch((err) => { if (active && err.status !== 401) setError(err.message); })
      .finally(() => { if (active) setBooting(false); });
    return () => { active = false; closeStreams(); };
  }, []);

  useEffect(() => {
    const viewport = window.matchMedia("(max-width: 760px)");
    const resize = () => setCompact(viewport.matches);
    const connectivity = () => setOnline(navigator.onLine);
    viewport.addEventListener("change", resize);
    window.addEventListener("online", connectivity); window.addEventListener("offline", connectivity);
    return () => { viewport.removeEventListener("change", resize); window.removeEventListener("online", connectivity); window.removeEventListener("offline", connectivity); };
  }, []);

  useEffect(() => {
    if (pinned.current && messageArea.current) messageArea.current.scrollTop = messages.length ? messageArea.current.scrollHeight : 0;
    else if (messages.length) setUnread(true);
  }, [messages]);

  useEffect(() => {
    if (!user) return;
    orders.filter((order) => !["DELIVERED", "CANCELLED"].includes(order.status)).forEach((order) => listenOrder(order.id));
  }, [orders, user]);

  useEffect(() => {
    if (!approval) return;
    const delay = Math.max(0, new Date(approval.value.expires_at).getTime() - Date.now());
    const timer = setTimeout(() => { setApproval(null); setNotice("That review has expired. Review your cart again when you’re ready."); }, delay);
    return () => clearTimeout(timer);
  }, [approval]);

  async function authenticate(payload, mode) {
    if (!begin()) return;
    try {
      const result = await api(`/api/auth/${mode === "login" ? "login" : "signup"}`, { method: "POST", body: JSON.stringify(payload) });
      setUser(result.user); setSessionExpired(false); setPane("chat"); await refresh(true);
    } catch (err) { reportError(err); } finally { end(); }
  }

  async function send(message = draft) {
    const text = message.trim();
    if (!text || !begin()) return;
    if (message === draft) setDraft("");
    setPane("chat"); setApproval(null); setNotice(""); setStreamState("Checking your request"); pinned.current = true;
    const responseId = crypto.randomUUID();
    setMessages((list) => list.concat([{ id: crypto.randomUUID(), role: "user", text }, { id: responseId, role: "assistant", text: "", trace: [] }]));
    try {
      const response = await fetch("/api/chat/stream", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, conversation_id: conversation }) });
      if (!response.ok) {
        const err = new Error(response.status === 401 ? "Your session ended." : "The conversation could not be reached. Check your saved cart before trying again.");
        err.status = response.status; throw err;
      }
      await readChatStream(response, (event, data) => {
        if (event === "meta") setConversation(data.conversation_id);
        if (event === "delta") setMessages((list) => list.map((item) => item.id === responseId ? { ...item, text: item.text + data.text } : item));
        if (event === "tool") {
          setStreamState(data.state === "started" ? toolLabels[data.tool]?.[0] || "Checking your request" : "Checking your request");
          if (data.state === "completed") setMessages((list) => list.map((item) => item.id === responseId ? {
            ...item, trace: [...item.trace, data.tool], ...(data.tool === "search_restaurants" ? { choices: data.choices || [] } : {}),
          } : item));
        }
        if (event === "done") {
          setMessages((list) => list.map((item) => item.id === responseId ? { ...item, trace: data.tool_trace || [], approval: data.approval, order: data.order } : item));
          setApproval(data.approval ? { messageId: responseId, value: data.approval } : null);
          if (data.approval && pinned.current) requestAnimationFrame(() => document.getElementById(`review-${responseId}`)?.focus({ preventScroll: true }));
        }
      });
      await refresh();
    } catch (err) {
      reportError(err);
      setMessages((list) => list.map((item) => item.id === responseId ? { ...item, interrupted: true,
        text: item.text || "This reply was interrupted. Check your saved conversation and cart before sending again." } : item));
      await refresh().catch(() => {});
    } finally { setStreamState(""); end(); }
  }

  async function startNewChat() {
    if (!begin()) return;
    try { const data = await api("/api/chat/new", { method: "POST" }); restoreMessages(data); setPane("chat"); setDraft(""); setNotice(""); }
    catch (err) { reportError(err); } finally { end(); }
  }

  async function restore() {
    if (!begin()) return;
    try { await refresh(true); } catch (err) { reportError(err); } finally { end(); }
  }

  async function changeQuantity(item, quantity) {
    if (!begin()) return;
    try {
      const result = await api(`/api/cart/items/${item.dish_id}`, { method: "PATCH", body: JSON.stringify({ quantity }) });
      setCart(result); setApproval(null);
      setNotice(quantity ? "Quantity updated. Review the new total before confirming." : `${item.name} removed from your order.`);
    } catch (err) { reportError(err); } finally { end(); }
  }

  async function chooseDish(dish) {
    if (!begin()) return;
    try {
      const result = await api("/api/cart/items", { method: "POST", body: JSON.stringify({ dish_id: dish.dish_id, quantity: 1 }) });
      setCart(result); setApproval(null);
    } catch (err) { reportError(err); end(); return; }
    end();
    await send("Preview my cart");
  }

  async function cancelOrder(id) {
    if (!begin()) return;
    try {
      const order = await api(`/api/orders/${id}/cancel`, { method: "POST" });
      setOrders((list) => list.map((item) => item.id === id ? order : item)); addOrderUpdate(order); setNotice("Order cancelled.");
    } catch (err) { reportError(err); } finally { end(); }
  }

  async function saveProfile(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    if (!begin()) return;
    try {
      const result = await api("/api/auth/profile", { method: "PATCH", body: JSON.stringify({
        address: values.get("address").trim(), city: values.get("city"), diet: values.get("diet"),
        allergens: values.get("allergens").split(",").map((value) => value.trim()).filter(Boolean), budget: Number(values.get("budget")),
      }) });
      setUser(result.user); setApproval(null); setEditingProfile(false);
      setProfileMessage("Saved. Review your cart again before confirming."); await refresh();
    } catch (err) { reportError(err); } finally { end(); }
  }

  async function signOut() {
    if (!begin()) return;
    try { await api("/api/auth/logout", { method: "POST" }); resetSession(); setDraft(""); }
    catch (err) { reportError(err); } finally { end(); }
  }

  function addOrderUpdate(order) {
    if (orderStatuses.current.get(order.id) === order.status) return;
    orderStatuses.current.set(order.id, order.status);
    setMessages((list) => list.concat({ id: crypto.randomUUID(), role: "status", order }));
  }

  function listenOrder(id) {
    if (orderStreams.current.has(id)) return;
    const stream = new EventSource(`/api/orders/${id}/events`);
    orderStreams.current.set(id, stream);
    stream.addEventListener("status", (event) => {
      const order = JSON.parse(event.data);
      const previous = orderStatuses.current.get(id);
      setOrders((list) => list.map((item) => item.id === id ? order : item));
      if (previous && previous !== order.status) addOrderUpdate(order);
      else orderStatuses.current.set(id, order.status);
      if (["DELIVERED", "CANCELLED"].includes(order.status)) { stream.close(); orderStreams.current.delete(id); }
    });
    // EventSource reconnects after each finite server stream.
  }

  function openPreferences() {
    setPane("order"); setEditingProfile(true);
    requestAnimationFrame(() => document.getElementById("preferences-title")?.scrollIntoView({ block: "start" }));
  }
  function viewOrder(id) {
    setPane("order"); setSelectedOrder(id);
    requestAnimationFrame(() => document.getElementById(`order-${id}`)?.scrollIntoView({ block: "nearest" }));
  }
  function choosePrompt(message) { setDraft(message); composer.current?.focus(); }
  function scrollLatest() {
    pinned.current = true; userScrollAt.current = 0; setUnread(false);
    if (messageArea.current) messageArea.current.scrollTop = messageArea.current.scrollHeight;
  }

  const blocked = busy || !online;
  const count = cart.items.reduce((sum, item) => sum + item.quantity, 0);
  if (booting) return <div className="boot-screen"><Brand /><div role="status"><div className="boot-lines" aria-hidden="true"><span /><span /><span /></div><p>Opening Twiggy…</p></div></div>;
  if (!user) return <AuthView busy={blocked} error={!online ? "You’re offline. Reconnect to sign in." : error} draft={draft} onDraft={setDraft} onAuthenticate={authenticate} onClearError={() => setError("")} initialMode={sessionExpired ? "login" : "signup"} />;

  return <div className="app-shell">
    <a className="skip-link" href="#conversation">Skip to conversation</a>
    <header className="topbar"><Brand /><div className="header-user"><button type="button" className="location-button" onClick={openPreferences}><Icon name="pin" size={17} /><span>{user.city}</span><Icon name="down" size={13} /></button>
      <button className="new-chat" type="button" disabled={blocked} onClick={startNewChat} aria-label="Start a new conversation, keeping your cart"><Icon name="plus" size={17} /><span>New chat</span></button>
      <button className="account-button" type="button" disabled={blocked} onClick={signOut}>Sign out</button></div></header>
    {compact && <nav className="mobile-tabs" role="tablist" aria-label="Ordering workspace">{[["chat", "Conversation"], ["order", "Your order"]].map(([key, label]) => <button key={key} id={`tab-${key}`} type="button" role="tab" aria-selected={pane === key} aria-controls={key === "chat" ? "conversation" : "order-panel"} tabIndex={pane === key ? 0 : -1}
      onClick={() => setPane(key)} onKeyDown={(event) => { if (["ArrowLeft", "ArrowRight"].includes(event.key)) { event.preventDefault(); const next = key === "chat" ? "order" : "chat"; setPane(next); requestAnimationFrame(() => document.getElementById(`tab-${next}`)?.focus()); } }}>
      {label}{key === "order" && count > 0 && <span className="tab-count">{count}</span>}</button>)}</nav>}
    <main className="workspace">
      {!online && <Notice error>You’re offline. Your draft is kept here; reconnect before making changes.</Notice>}
      {error && <Notice error onDismiss={() => setError("")} action={busy ? undefined : "Check saved cart & conversation"} onAction={restore}>{error}</Notice>}
      <div className="workspace-grid">
        <section className={`chat-column${messages.length ? " has-conversation" : ""}`} hidden={compact && pane !== "chat"} id="conversation" aria-labelledby="conversation-title" role={compact ? "tabpanel" : undefined}>
          <div className="conversation-heading"><h1 id="conversation-title">{messages.length ? "Your conversation" : "What sounds good today?"}</h1><span className="kitchen-label">Demo kitchen</span></div>
          <div className="messages" ref={messageArea} role="log" aria-live={busy ? "off" : "polite"} aria-label="Conversation with Genie" onScroll={(event) => {
            if (Date.now() - userScrollAt.current > 1000) return;
            const el = event.currentTarget; pinned.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
            if (pinned.current) setUnread(false);
          }} onWheel={() => { userScrollAt.current = Date.now(); }} onTouchMove={() => { userScrollAt.current = Date.now(); }} onPointerDown={(event) => {
            if (event.target === event.currentTarget) userScrollAt.current = Date.now();
          }}>
            {messages.length === 0 && <div className="welcome"><div className="welcome-copy"><p>A dish, a craving, a budget.<br />Start with whatever you have in mind.</p><figure className="welcome-food"><img src="https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&q=85" alt="Crisp dosa with chutneys and sambar" width="500" height="240" /><figcaption>Dosa, chutney, sambar. A good place to start.</figcaption></figure></div>
              <div className="prompt-list" aria-label="Suggested requests">{prompts.map((prompt) => <button className="prompt-card" type="button" key={prompt.title} onClick={() => choosePrompt(prompt.message)}><span><b>{prompt.title}</b><small>{prompt.detail}</small></span><Icon name="right" size={18} /></button>)}</div></div>}
            {messages.map((message) => message.role === "status" ? <article className="order-update" key={message.id}><Icon name="bag" size={19} /><div><b>{statuses[message.order.status]?.label}</b><p>{message.order.restaurant} · {money(message.order.total)}</p></div><button className="text-action" type="button" onClick={() => viewOrder(message.order.id)}>View order</button></article> : <article key={message.id} className={`message ${message.role}${message.interrupted ? " interrupted" : ""}`}>
              <div className="message-label">{message.role === "user" ? "You" : <><span className="genie-mark" aria-hidden="true">t</span>Twiggy</>}</div>
              <div className="message-content">{message.order ? <section className="placed-receipt" aria-label="Placed order"><Icon name="check" size={22} /><h3>Your order is in.</h3><p>{message.order.restaurant} · {money(message.order.total)}</p><p>{statuses[message.order.status]?.label} · {message.order.address}</p><button className="text-action" type="button" onClick={() => viewOrder(message.order.id)}>View your order<Icon name="right" size={16} /></button></section>
                : message.approval ? <ApprovalCard id={`review-${message.id}`} value={message.approval} active={approval?.messageId === message.id} busy={blocked} onConfirm={() => send("yes")} onKeep={() => send("no")} />
                : message.text ? <div className="message-body">{message.role === "assistant" ? <MessageText text={message.text} hideTables={message.choices?.length > 0 && message === messages.at(-1)} /> : message.text}</div> : <div className="working-message" role="status"><span className="working-dot" aria-hidden="true" />{streamState || "Checking your request"}</div>}
                {message.choices?.length > 0 && !message.approval && !message.order && message === messages.at(-1) && <section className="menu-choices" aria-label="Dishes from the menu"><h3>From the menu</h3><ul>{message.choices.map((dish) => <li key={dish.dish_id}><div><h4>{dish.name}</h4><p>{dish.restaurant} · About {dish.eta_minutes} min</p><strong>{money(dish.price)}</strong></div><button className="secondary" type="button" disabled={blocked} aria-label={`Add one ${dish.name} from ${dish.restaurant}`} onClick={() => chooseDish(dish)}>Add<Icon name="plus" size={16} /></button></li>)}</ul></section>}
                {message.trace?.length > 0 && <details className="trace"><summary>What I checked<span>{message.trace.length} {message.trace.length === 1 ? "check" : "checks"}</span><Icon name="down" size={14} /></summary><ol>{message.trace.map((tool, at) => <li key={`${tool}-${at}`}><Icon name="check" size={14} /><span>{toolLabels[tool]?.[1] || "Checked your request"}<code>{tool}</code></span></li>)}</ol></details>}
                {message.interrupted && <p className="interrupted-note">Reply interrupted · your saved cart may already have changed.</p>}
              </div>
            </article>)}
          </div>
          {unread && <button className="latest-button secondary" type="button" onClick={scrollLatest}>Back to latest<Icon name="down" size={15} /></button>}
          <div className="composer-area"><form className="composer" onSubmit={(event) => { event.preventDefault(); send(); }}>
            <label className="sr-only" htmlFor="message-input">Message Twiggy</label><textarea id="message-input" ref={composer} placeholder="Tell Twiggy what you’re craving…" rows="1" value={draft} maxLength={4000} disabled={!online}
              onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(); } }} />
            <button aria-label="Send message" className="send-button" type="submit" disabled={blocked || !draft.trim()}><Icon name="up" size={21} /></button></form>
            <div className="composer-help"><span>{busy ? streamState || "Twiggy is checking your request…" : "You’ll confirm the total before ordering."}</span>{draft.length > 3600 && <span>{draft.length}/4000</span>}
              {compact && count > 0 && <button className="text-action" type="button" onClick={() => setPane("order")}>View order · {money(cart.total)}</button>}</div>
          </div>
        </section>
        <aside className="side-column" hidden={compact && pane !== "order"} id="order-panel" aria-label="Your order and preferences" role={compact ? "tabpanel" : undefined}>
          <OrderPanel user={user} cart={cart} orders={orders} selectedOrder={selectedOrder} setSelectedOrder={setSelectedOrder} busy={blocked} onQuantity={changeQuantity} onReview={() => send("Preview my cart")} onRefresh={restore} onTrack={(id) => send(`Track order ${id}`)} onCancel={cancelOrder}
            onSaveProfile={saveProfile} editingProfile={editingProfile} setEditingProfile={setEditingProfile} profileMessage={profileMessage} notice={notice} onDismissNotice={() => setNotice("")} />
        </aside>
      </div>
    </main>
    <footer className="footer"><span>Food, by conversation.</span><span>Demo kitchen · Simulated orders</span></footer>
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);
