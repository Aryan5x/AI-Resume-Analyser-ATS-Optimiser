// Privacy policy and terms of use: public pages (linked from the landing footer and the Google sign-in consent screen).
import { TLink } from "../components/Curtains.jsx";
import { Brand, ThemeToggle } from "../components/UI.jsx";
import { usePaper, useTitle } from "../lib/hooks.js";

const UPDATED = "12 November 2026";
const CONTACT = "https://github.com/Aryan5x/AI-Resume-Analyser-ATS-Optimiser/issues";

function Privacy() {
  return (
    <>
      <h1>Privacy policy</h1>
      <p className="legal-meta">Last updated {UPDATED}</p>
      <p>ResumeIQ analyses your resume against job descriptions, estimates an ATS score and suggests improvements. This page explains what we collect, why, and how you can delete it.</p>

      <h2>What we collect</h2>
      <ul>
        <li><b>Account details.</b> Your e-mail address and name. If you sign in with Google, we receive only your name, e-mail address and profile picture from Google; we do not get your Google password or access to your Gmail, Drive or contacts.</li>
        <li><b>Resumes you upload.</b> The file (PDF or DOCX) and the text, sections and skills we extract from it.</li>
        <li><b>What you create in the app.</b> Job descriptions you paste, analyses, resume versions, saved jobs and the applications you track.</li>
        <li><b>Billing records.</b> If you upgrade, your plan and payment status. Card and bank details are handled by the payment provider (Razorpay) and never reach our servers.</li>
      </ul>

      <h2>How we use it</h2>
      <ul>
        <li>To sign you in and keep your account secure.</li>
        <li>To parse your resume, compare it with job descriptions and show scores, missing skills and suggestions.</li>
        <li>For AI rewriting features, the relevant resume text and job description are sent to our AI provider (Google Gemini) to generate suggestions. They are not used by us for advertising.</li>
      </ul>
      <p>We do not sell your data, show ads, or share it with anyone except the service providers below, who process it only to run the app.</p>

      <h2>Where it is stored</h2>
      <ul>
        <li><b>Supabase</b> for sign-in and the database (your account and parsed resume data).</li>
        <li><b>Render</b> runs the application server that processes uploads.</li>
        <li><b>Vercel</b> serves the website.</li>
        <li><b>Google</b> for Google sign-in and AI suggestions, and <b>Brevo</b> to send account e-mails such as sign-up confirmation and password reset.</li>
      </ul>
      <p>Your browser keeps a sign-in token in local storage so you stay signed in. We do not use advertising or tracking cookies.</p>

      <h2>Keeping and deleting your data</h2>
      <p>Your data stays until you delete it. You can delete any resume at any time, which removes its file, parsed data, versions and analyses. You can delete your whole account from <b>Profile and billing → Delete account</b>, which permanently removes your account and everything in it.</p>

      <h2>Children</h2>
      <p>ResumeIQ is meant for job seekers and is not directed at children under 13.</p>

      <h2>Changes and contact</h2>
      <p>If this policy changes, we will update this page and the date above. Questions or requests: <a href={CONTACT} target="_blank" rel="noreferrer">contact us on GitHub</a>.</p>
    </>
  );
}

function Terms() {
  return (
    <>
      <h1>Terms of use</h1>
      <p className="legal-meta">Last updated {UPDATED}</p>
      <p>By creating an account or using ResumeIQ you agree to these terms.</p>

      <h2>The service</h2>
      <p>ResumeIQ parses resumes, compares them with job descriptions, estimates an ATS score and suggests edits. Scores are estimates produced by the app's own models; they are not the score any employer's system will give, and no outcome such as an interview or job offer is guaranteed.</p>

      <h2>Your account and content</h2>
      <ul>
        <li>Keep your sign-in details safe; you are responsible for activity on your account.</li>
        <li>You keep ownership of the resumes and text you upload. You give us permission to store and process them only to provide the service to you.</li>
        <li>Upload only content you have the right to use, and review every suggestion before using it. The rewriter is built not to invent achievements, but you are responsible for what you send to employers.</li>
      </ul>

      <h2>Acceptable use</h2>
      <p>Do not misuse the service: no attempts to break or overload it, access other people's data, upload malware, or use it for anything unlawful. We may suspend accounts that do.</p>

      <h2>Plans and payments</h2>
      <p>The free plan has usage limits. Pro features are billed through Razorpay at the price shown on the pricing page. You can stop renewing at any time; access continues until the end of the paid period.</p>

      <h2>Availability and liability</h2>
      <p>The service is provided as it is, without warranties. We work to keep it running and your data safe, but we are not liable for indirect losses or for decisions made using its estimates.</p>

      <h2>Changes and contact</h2>
      <p>We may update these terms and will change the date above when we do. Questions: <a href={CONTACT} target="_blank" rel="noreferrer">contact us on GitHub</a>. See also the <TLink to="/privacy">privacy policy</TLink>.</p>
    </>
  );
}

export default function Legal({ doc }) {
  usePaper();
  useTitle(`${doc === "terms" ? "Terms of use" : "Privacy policy"} · ResumeIQ`);
  return (
    <div className="landing">
      <nav className="public-nav">
        <Brand />
        <div className="links">
          <TLink className="navlink hide-sm" to="/pricing">Pricing</TLink>
          <span style={{ margin: "0 4px" }}><ThemeToggle /></span>
          <TLink className="btn" to="/auth">Sign in</TLink>
        </div>
      </nav>
      <main className="legal">{doc === "terms" ? <Terms /> : <Privacy />}</main>
      <footer className="site row between">
        <span>© 2026 ResumeIQ</span>
        <span className="row" style={{ gap: 16 }}><TLink to="/privacy">Privacy</TLink><TLink to="/terms">Terms</TLink></span>
      </footer>
    </div>
  );
}
