import React from "react";
import { parseMessage } from "./message-format.js";

export const money = (value) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency: "INR", maximumFractionDigits: 0,
}).format(value || 0);
export const dietNames = { veg: "Vegetarian", nonveg: "Non-vegetarian", jain: "Jain", eggetarian: "Eggetarian" };
export const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
export const statuses = {
  PLACED: { label: "Order placed", detail: "Your order is with the restaurant." },
  ACCEPTED: { label: "Kitchen confirmed", detail: "The restaurant has accepted your order." },
  PREPARING: { label: "Preparing your food", detail: "Your meal is being prepared." },
  OUT_FOR_DELIVERY: { label: "On the way", detail: "Your order is out for delivery." },
  DELIVERED: { label: "Delivered", detail: "Your order has arrived." },
  CANCELLED: { label: "Cancelled", detail: "This order was cancelled." },
};
export const toolLabels = {
  search_restaurants: ["Finding restaurants", "Searched restaurants"],
  get_menu: ["Reading the menu", "Checked the menu"],
  add_to_cart: ["Updating your cart", "Updated your cart"],
  view_cart: ["Checking your cart", "Checked your cart"],
  preview_order: ["Reviewing your total", "Reviewed your total"],
  place_order: ["Placing your order", "Placed your order"],
  track_order: ["Checking your order", "Checked order status"],
  cancel_order: ["Cancelling your order", "Cancelled the order"],
};

export function Icon({ name, size = 20, ...props }) {
  const paths = {
    up: <><path d="M12 19V5M5 12l7-7 7 7" /></>,
    right: <><path d="M5 12h14m-6-6 6 6-6 6" /></>,
    down: <path d="m6 9 6 6 6-6" />,
    plus: <path d="M12 5v14M5 12h14" />,
    minus: <path d="M5 12h14" />,
    close: <path d="m6 6 12 12M18 6 6 18" />,
    check: <path d="m5 12 4 4L19 6" />,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M6.1 6a8 8 0 0 1 13.1 3M4.8 15A8 8 0 0 0 18 18" /></>,
    bag: <><path d="M5 8h14l1 13H4L5 8Z" /><path d="M9 8V6a3 3 0 0 1 6 0v2" /></>,
    pin: <><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z" /><circle cx="12" cy="10" r="2" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    edit: <><path d="m14 5 5 5M4 20l5-1L20 8a2.1 2.1 0 0 0-5-5L4 14l-1 7Z" /></>,
    copy: <><rect x="8" y="8" width="12" height="13" rx="2" /><path d="M16 8V3H4v13h4" /></>,
    info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6m0-10v.1" /></>,
    chat: <path d="M21 14a4 4 0 0 1-4 4H9l-6 4V6a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v8Z" />,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[name] || paths.info}</svg>;
}

export function Brand() {
  return <a className="brand" href="/" aria-label="Twiggy Genie home">twiggy<span className="brand-light">genie</span><span className="brand-period" aria-hidden="true">.</span></a>;
}

export function MessageText({ text, hideTables = false }) {
  const tokens = (items, prefix) => items.map((token, index) => {
    const key = `${prefix}-${index}`;
    if (token.type === "strong") return <strong key={key}>{token.text}</strong>;
    if (token.type === "em") return <em key={key}>{token.text}</em>;
    if (token.type === "code") return <code key={key}>{token.text}</code>;
    return token.text;
  });
  return <div className="formatted-message">{parseMessage(text).map((block, index) => {
    const key = `block-${index}`;
    if (block.type === "paragraph") return <p key={key}>{tokens(block.children, key)}</p>;
    if (block.type === "table" && hideTables) return null;
    if (block.type === "table") return <div key={key} className="message-table" role="region" aria-label="Comparison table" tabIndex={0}>
      <table><thead><tr>{block.headers.map((cell, column) => <th key={column} scope="col">{tokens(cell, `${key}-h-${column}`)}</th>)}</tr></thead>
        <tbody>{block.rows.map((row, rowIndex) => <tr key={rowIndex}>{row.map((cell, column) => <td key={column}>{tokens(cell, `${key}-${rowIndex}-${column}`)}</td>)}</tr>)}</tbody>
      </table></div>;
    const List = block.type === "ordered-list" ? "ol" : "ul";
    return <List key={key}>{block.items.map((item, at) => <li key={at}>{tokens(item, `${key}-${at}`)}</li>)}</List>;
  })}</div>;
}

export function Notice({ children, onDismiss, action, onAction, error = false }) {
  return <div className={`notice${error ? " notice-error" : ""}`} role={error ? "alert" : "status"}>
    <Icon name="info" size={18} /><div><p>{children}</p>{action && <button type="button" className="text-action" onClick={onAction}>{action}</button>}</div>
    {onDismiss && <button type="button" className="icon-button notice-dismiss" aria-label="Dismiss message" onClick={onDismiss}><Icon name="close" size={16} /></button>}
  </div>;
}

export function ApprovalCard({ id, value, active, busy, onConfirm, onKeep }) {
  const high = value.stage === "high_value";
  return <section id={id} tabIndex={-1} className={`approval-card${!active ? " approval-archived" : ""}`} aria-label={high ? "Second confirmation" : "Order review"}>
    <div className="approval-heading"><div><h3>{!active ? "Earlier order review" : high ? "One more confirmation" : "Your order, ready to review"}</h3><p>{value.restaurant}</p></div><Icon name={high ? "info" : "bag"} size={22} /></div>
    {high && <p className="high-value-note">This order is over ₹2,000. Please confirm the total once more before it is placed.</p>}
    {!high && <ul className="review-lines">{value.items.map((item) => <li key={item.dish_id}><span><b>{item.quantity} ×</b> {item.name}</span><span>{money(item.line_total)}</span></li>)}</ul>}
    <div className="review-total"><span>Total</span><strong>{money(value.total)}</strong></div>
    <div className="review-delivery"><Icon name="pin" size={17} /><span>{high ? `${value.items.reduce((sum, item) => sum + item.quantity, 0)} items · ` : ""}{value.address}</span></div>
    {!high && value.eta_minutes != null && <div className="review-delivery"><Icon name="clock" size={17} /><span>About {value.eta_minutes} minutes</span></div>}
    {value.budget_warning && <p className="budget-note">{value.budget_warning}</p>}
    {active ? <><div className="approval-actions"><button className="primary" type="button" disabled={busy} onClick={onConfirm}>
      {high ? `Yes, place order · ${money(value.total)}` : value.total > 2000 ? "Yes, continue" : `Yes, confirm · ${money(value.total)}`}<Icon name="right" size={18} /></button>
      <button className="secondary" type="button" disabled={busy} onClick={onKeep}>Keep editing</button></div><p className="approval-footnote">You can also reply “yes” or “no” in the conversation. Orders are simulated.</p></>
      : <p className="archived-note">Earlier review · use the latest review to confirm.</p>}
  </section>;
}
