import React, { useState } from "react";
import { cities, dietNames, Icon, money, Notice, statuses } from "./ui.jsx";

const lifecycle = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

function OrderDetails({ order, busy, onCancel, onTrack }) {
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [copied, setCopied] = useState(false);
  const current = lifecycle.indexOf(order.status);
  const cancellable = ["PLACED", "ACCEPTED"].includes(order.status);

  async function copyReference() {
    try { await navigator.clipboard.writeText(order.id); setCopied(true); }
    catch { setCopied(false); }
  }

  return <div className="order-details">
    <p className="order-status-detail">{statuses[order.status]?.detail}</p>
    {cancellable && !confirmCancel && <button className="text-action cancel-action" type="button" disabled={busy} onClick={() => setConfirmCancel(true)}>Cancel order</button>}
    {cancellable && confirmCancel && <div className="cancel-confirm"><p>Cancel this simulated order?</p><div><button className="secondary" type="button" disabled={busy} onClick={() => { onCancel(); setConfirmCancel(false); }}>Yes, cancel order</button><button className="text-action" type="button" onClick={() => setConfirmCancel(false)}>Keep order</button></div></div>}
    {order.status !== "CANCELLED" && <ol className="order-timeline" aria-label="Order progress">{lifecycle.map((status, at) => <li key={status} className={at < current ? "complete" : at === current ? "current" : ""} aria-current={at === current ? "step" : undefined}>
      <span className="timeline-marker" aria-hidden="true">{at < current ? <Icon name="check" size={12} /> : null}</span><span>{statuses[status].label}</span></li>)}</ol>}
    <ul className="order-detail-items">{order.items.map((item) => <li key={item.dish_id}><span>{item.quantity} × {item.name}</span><span>{money(item.unit_price * item.quantity)}</span></li>)}</ul>
    <p className="order-address"><Icon name="pin" size={16} /><span>{order.address}</span></p>
    <details className="order-reference"><summary>Order reference</summary><div><code>{order.id}</code><button className="icon-button" type="button" onClick={copyReference} aria-label="Copy order reference"><Icon name={copied ? "check" : "copy"} size={16} /></button></div>{copied && <span role="status">Copied</span>}</details>
    <div className="order-detail-actions"><button className="text-action" type="button" disabled={busy} onClick={onTrack}>Ask Twiggy about this order<Icon name="right" size={16} /></button></div>
  </div>;
}

export default function OrderPanel({ user, cart, orders, selectedOrder, setSelectedOrder, busy, onQuantity, onReview, onRefresh, onTrack, onCancel, onSaveProfile,
  editingProfile, setEditingProfile, profileMessage, notice, onDismissNotice }) {
  const [showAll, setShowAll] = useState(false);
  const visibleOrders = showAll || orders.findIndex((order) => order.id === selectedOrder) >= 3 ? orders : orders.slice(0, 3);
  const count = cart.items.reduce((sum, item) => sum + item.quantity, 0);
  return <>
    <section className="cart-section" aria-labelledby="cart-title">
      <div className="side-heading"><div><h2 id="cart-title">Your order <span>{count ? `${count} ${count === 1 ? "item" : "items"}` : ""}</span></h2>
        {cart.restaurant && <p className="restaurant-name">{cart.restaurant}</p>}</div><button className="icon-button" type="button" disabled={busy} onClick={onRefresh} aria-label="Refresh cart and orders"><Icon name="refresh" size={18} /></button></div>
      {cart.items.length ? <>
        <div className="cart-items">{cart.items.map((item) => <div className="cart-item" key={item.dish_id}>
          <div className="cart-item-top"><div><h3>{item.name}</h3><p>{money(item.unit_price)} each</p></div><strong>{money(item.line_total)}</strong></div>
          <div className="cart-line-actions"><div className="quantity-control" aria-label={`Quantity for ${item.name}`}>
            <button type="button" disabled={busy || item.quantity <= 1} aria-label={`Decrease ${item.name} quantity`} onClick={() => onQuantity(item, item.quantity - 1)}><Icon name="minus" size={16} /></button>
            <span aria-live="polite">{item.quantity}</span><button type="button" disabled={busy || item.quantity >= 20} aria-label={`Increase ${item.name} quantity`} onClick={() => onQuantity(item, item.quantity + 1)}><Icon name="plus" size={16} /></button></div>
            <button className="text-action remove-item" type="button" disabled={busy} onClick={() => onQuantity(item, 0)} aria-label={`Remove ${item.name}`}>Remove</button></div>
        </div>)}</div>
        {cart.delivery_warning ? <Notice error>{cart.delivery_warning} Choose a restaurant in {user.city} before reviewing.</Notice> : cart.eta_minutes != null && <p className="cart-eta"><Icon name="clock" size={16} />About {cart.eta_minutes} minutes</p>}
        <div className="cart-total"><span>Total</span><strong>{money(cart.total)}</strong></div>
        {cart.budget_warning && <p className="budget-note">{cart.budget_warning}</p>}
        <button className="primary checkout-review" type="button" disabled={busy || Boolean(cart.delivery_warning)} onClick={onReview}>Review order<Icon name="right" size={18} /></button>
        <p className="cart-footnote">Review your address and total before confirming.</p>
      </> : <div className="empty-cart"><Icon name="bag" size={30} /><h3>Your next meal goes here.</h3><p>Ask Twiggy for a dish or a few options. Your picks will appear here.</p></div>}
      {notice && <Notice onDismiss={onDismissNotice}>{notice}</Notice>}
    </section>
    <section className="orders-section" aria-labelledby="orders-title"><div className="side-heading"><h2 id="orders-title">Recent orders</h2><span className="section-count">{orders.length || ""}</span></div>
      {orders.length ? <div className="orders">{visibleOrders.map((order) => <div key={order.id} id={`order-${order.id}`} className="order-entry">
        <button className="order-row" type="button" aria-expanded={selectedOrder === order.id} onClick={() => setSelectedOrder(selectedOrder === order.id ? null : order.id)}>
          <span className={`status-dot ${order.status.toLowerCase()}`} aria-hidden="true" /><span className="order-copy"><b>{order.restaurant}</b><small>{statuses[order.status]?.label} · {money(order.total)}</small></span><Icon name="down" size={16} className={selectedOrder === order.id ? "chevron-open" : ""} /></button>
        {selectedOrder === order.id && <OrderDetails order={order} busy={busy} onCancel={() => onCancel(order.id)} onTrack={() => onTrack(order.id)} />}
      </div>)}{orders.length > 3 && <button className="text-action" type="button" onClick={() => { setShowAll(!showAll); setSelectedOrder(null); }}>{showAll ? "Show fewer orders" : `Show all ${orders.length} orders`}</button>}</div> : <p className="no-orders">Placed orders and live updates will appear here.</p>}
    </section>
    <section className="profile-note" aria-labelledby="preferences-title"><div className="side-heading"><h2 id="preferences-title">Delivery &amp; preferences</h2>
      <button type="button" className="icon-button" aria-expanded={editingProfile} aria-label={editingProfile ? "Close preferences" : "Edit preferences and address"} disabled={busy} onClick={() => setEditingProfile(!editingProfile)}><Icon name={editingProfile ? "close" : "edit"} size={17} /></button></div>
      <p className="profile-address"><Icon name="pin" size={16} />{user.address}</p><p className="profile-diet">{dietNames[user.diet]} <span>· {money(user.budget)} usual budget</span></p>
      <p className="allergy-note">{user.allergens.length ? `Avoiding ${user.allergens.join(", ").replaceAll("_", " ")}` : "No allergies saved. Add any before choosing food."}</p>
      {profileMessage && <p className="profile-saved" role="status"><Icon name="check" size={16} />{profileMessage}</p>}
      {editingProfile && <form className="auth-form profile-form" onSubmit={onSaveProfile}><fieldset disabled={busy}>
        <label htmlFor="profile-address">Delivery address</label><input id="profile-address" name="address" defaultValue={user.address} maxLength={500} required />
        <label htmlFor="profile-city">City</label><select id="profile-city" name="city" defaultValue={user.city}>{cities.map((city) => <option key={city}>{city}</option>)}</select>
        <label htmlFor="profile-diet">Dietary preference</label><select id="profile-diet" name="diet" defaultValue={user.diet}>{Object.entries(dietNames).map(([value, name]) => <option key={value} value={value}>{name}</option>)}</select>
        <label htmlFor="profile-allergens">Allergies</label><input id="profile-allergens" name="allergens" defaultValue={user.allergens.join(", ")} placeholder="e.g. peanut, dairy" maxLength={500} aria-describedby="profile-allergy-help" /><p className="field-help" id="profile-allergy-help">Separate allergies with commas.</p>
        <label htmlFor="profile-budget">Usual budget (₹)</label><input id="profile-budget" name="budget" type="number" min="0" max="1000000" defaultValue={user.budget} required />
        <div className="profile-form-actions"><button className="primary" type="submit">Save changes</button><button className="text-action" type="button" onClick={() => setEditingProfile(false)}>Cancel</button></div>
      </fieldset></form>}
    </section>
  </>;
}
