import Link from "next/link";

export default function Home() {
  return (
    <main className="aranya-shell">
      <section className="aranya-world" aria-label="ARANYA unified entry">
        <div className="topline"><span>ARANYA</span><span className="status">Qualification in progress</span></div>
        <div className="welcome">
          <p className="kicker">PRESERVE · PROTECT · REGENERATE · EMPOWER</p>
          <h1>One living ecosystem.</h1>
          <p>Intelligent forest, biodiversity and nature-based economy infrastructure.</p>
          <p lang="hi">वन संरक्षण, समुदाय और प्रकृति-आधारित आजीविका के लिए एक साझा मंच।</p>
        </div>
        <nav className="domain-grid" aria-label="Application domains">
          <Link className="domain-card" href="/forest" prefetch={false}>
            <span className="domain-tag">Institutional ecosystem</span>
            <h2>Forest Department</h2>
            <p>Authorized conservation, wildfire management, evidence and virtual equipment operations.</p>
            <small lang="hi">वन विभाग कार्यक्षेत्र</small>
            <span className="domain-link">Enter departmental workspace</span>
            <span className="domain-status">Synthetic laboratory · no operational authority</span>
          </Link>
          <Link className="domain-card" href="/economy" prefetch={false}>
            <span className="domain-tag">Participatory ecosystem</span>
            <h2>Nature-based economy</h2>
            <p>Communities, livelihoods, producers, services, networks and legitimate value exchange.</p>
            <small lang="hi">प्रकृति-आधारित आजीविका</small>
            <span className="domain-link">Enter economy workspace</span>
            <span className="domain-status">Prototype · real onboarding not authorized</span>
          </Link>
        </nav>
        <section className="domain-notice" aria-label="Authority and access">
          <h2>Shared infrastructure. Separate authority.</h2>
          <p>Choosing a workspace does not authenticate you, grant access, authorize a transaction or create statutory permission. Departmental and commercial records remain governed by their own access rules.</p>
          <p>Production, physical activation and real participant onboarding remain on hold.</p>
        </section>
      </section>
    </main>
  );
}
