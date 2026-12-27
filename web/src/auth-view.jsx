import React, { useRef, useState } from "react";
import { Brand, cities, dietNames, Icon, Notice } from "./ui.jsx";

export default function AuthView({ busy, error, draft, onDraft, onAuthenticate, onClearError, initialMode = "signup" }) {
  const [mode, setMode] = useState(initialMode);
  const [showPassword, setShowPassword] = useState(false);
  const email = useRef(null);

  function show(nextMode) {
    if (busy) return;
    setMode(nextMode);
    onClearError();
    requestAnimationFrame(() => email.current?.focus());
  }

  async function submit(event) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const payload = { email: values.get("email").trim(), password: values.get("password") };
    if (mode === "signup") Object.assign(payload, {
      city: values.get("city"), diet: values.get("diet"), budget: Number(values.get("budget") || 500),
      allergens: (values.get("allergens") || "").split(",").map((value) => value.trim()).filter(Boolean),
    });
    await onAuthenticate(payload, mode);
  }

  function choose(message) {
    onDraft(message);
    show("signup");
  }

  return <main className="auth-page">
    <a className="skip-link" href="#auth-title">Skip to account form</a>
    <header className="landing-header"><Brand /><nav aria-label="Getting started">
      <a href="#how-it-works">How it works</a>
      <button type="button" disabled={busy} onClick={() => show(mode === "login" ? "signup" : "login")}>{mode === "login" ? "Create account" : "Sign in"}<Icon name="right" size={16} /></button>
    </nav></header>
    <div className="auth-layout">
      <section className="auth-story" aria-labelledby="auth-story-title">
        <div className="auth-story-copy"><h1 id="auth-story-title">Tell us what<br />you’re hungry for.</h1>
          <p>Something spicy? Lunch under ₹300? Twiggy finds dishes for your city, diet and budget. You make the final call.</p>
          <button className="mobile-start text-action" type="button" onClick={() => show("signup")}>Get started<Icon name="right" size={18} /></button>
        </div>
        <figure className="food-photo"><img src="https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=1400&q=85"
          alt="South Indian dosa served with sambar and chutneys" width="700" height="350" fetchPriority="high" />
          <figcaption><span>Dosa, sambar &amp; chutney</span><span>A little lunch inspiration</span></figcaption></figure>
        <div className="landing-examples"><p>Try starting with…</p>
          <button type="button" onClick={() => choose("Find a vegetarian lunch under ₹300. Show me options only.")}>“A vegetarian lunch under ₹300”<Icon name="right" size={18} /></button>
          <button type="button" onClick={() => choose("Find a South Indian meal without dairy. Show me options only.")}>“South Indian, without dairy”<Icon name="right" size={18} /></button>
        </div>
      </section>
      <section className="auth-panel" aria-labelledby="auth-title">
        <div className="auth-panel-heading"><h2 id="auth-title">{mode === "login" ? "Welcome back." : "Create your account."}</h2>
          <p>{mode === "login" ? "Sign in to pick up where you left off." : "A few details, then we’ll find your next meal."}</p></div>
        {draft && <div className="saved-request"><Icon name="chat" size={18} /><p>Your request is saved. {mode === "login" ? "Sign in" : "Create an account"} to send it.</p></div>}
        <form onSubmit={submit} className="auth-form">
          <fieldset disabled={busy}>
            <label htmlFor="email">Email address</label>
            <input id="email" ref={email} name="email" type="email" autoComplete="email" maxLength={254} placeholder="you@example.com" required />
            <label htmlFor="password">Password</label>
            <div className="password-field"><input id="password" name="password" type={showPassword ? "text" : "password"}
              autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "login" ? 1 : 8} maxLength={256}
              aria-describedby={mode === "signup" ? "password-help" : undefined} required />
              <button type="button" onClick={() => setShowPassword(!showPassword)} aria-pressed={showPassword} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? "Hide" : "Show"}</button></div>
            {mode === "signup" && <>
              <p className="field-help" id="password-help">Use at least 8 characters.</p>
              <div className="profile-fields"><div><label htmlFor="city">Your city</label><select id="city" name="city" defaultValue="Bengaluru">{cities.map((city) => <option key={city}>{city}</option>)}</select></div>
                <div><label htmlFor="diet">Dietary preference</label><select id="diet" name="diet" defaultValue="veg">{Object.entries(dietNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></div></div>
              <details className="extra-preferences"><summary>Allergies &amp; a default budget <span>Optional</span><Icon name="down" size={16} /></summary>
                <div><label htmlFor="allergens">Allergies</label><input id="allergens" name="allergens" placeholder="e.g. peanut, dairy" maxLength={500} aria-describedby="allergen-help" />
                  <p className="field-help" id="allergen-help">Separate allergies with commas. You can update these later.</p>
                  <label htmlFor="budget">Usual budget per order</label><div className="rupee-input"><span aria-hidden="true">₹</span><input id="budget" name="budget" aria-label="Usual budget per order in rupees" type="number" min="0" max="1000000" defaultValue="500" /></div></div>
              </details>
            </>}
          </fieldset>
          {error && <Notice error>{error}</Notice>}
          <button className="primary auth-submit" type="submit" disabled={busy} aria-busy={busy}>{busy ? mode === "login" ? "Signing in…" : "Creating your account…" : mode === "login" ? "Sign in" : "Create account"}<Icon name="right" size={18} /></button>
        </form>
        <p className="auth-switch">{mode === "login" ? "New to Twiggy?" : "Already have an account?"} <button className="text-action" type="button" disabled={busy} onClick={() => show(mode === "login" ? "signup" : "login")}>{mode === "login" ? "Create an account" : "Sign in"}</button></p>
        <p className="auth-privacy">Demo kitchen. All orders here are simulated.</p>
      </section>
    </div>
    <section className="landing-cities" aria-label="Supported cities"><p>On the menu in</p><ul>{cities.map((city) => <li key={city}>{city}</li>)}</ul></section>
    <section id="how-it-works" className="landing-guide" aria-labelledby="guide-title">
      <div className="guide-intro"><h2 id="guide-title">A craving.<br />{" "}A conversation.<br />{" "}Your next meal.</h2><p>Keep the details that matter. Skip the endless menu scrolling.</p></div>
      <dl><div><dt>Tell Twiggy what you fancy</dt><dd>Name a dish, set a budget or ask for ideas. Add any allergies before choosing your food.</dd></div>
        <div><dt>Find a dish that fits</dt><dd>Twiggy checks menus against your dietary preferences and shows you prices and estimated arrival times.</dd></div>
        <div><dt>Review it. Then decide.</dt><dd>Check your cart, delivery address and total. An order is placed only after you confirm.</dd></div></dl>
    </section>
    <footer className="landing-footer"><Brand /><p>Demo kitchen · Simulated orders</p><button type="button" className="text-action" onClick={() => show(mode)}>{mode === "signup" ? "Get started" : "Sign in"}<Icon name="up" size={16} /></button></footer>
  </main>;
}
