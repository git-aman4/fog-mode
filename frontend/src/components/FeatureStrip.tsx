import { BellRing, CloudFog, GitFork, Timer } from 'lucide-react';

const FEATURES = [
  {
    icon: CloudFog,
    title: 'Fog Monitoring',
    text: 'Reads fog visibility at your junction and scales delay risk to match.',
  },
  {
    icon: Timer,
    title: 'Connection Awareness',
    text: 'Shows how likely each transfer is to break, and how much margin is left.',
  },
  {
    icon: GitFork,
    title: 'Backup Connections',
    text: 'Lists onward trains you could take if the planned one is missed.',
  },
  {
    icon: BellRing,
    title: 'Journey Alerts',
    text: 'Raises an alert in your inbox, and by email if you add one.',
  },
] as const;

export function FeatureStrip() {
  return (
    <section className="feature-strip" aria-labelledby="feature-strip-title">
      <h2 id="feature-strip-title" className="feature-strip-title">
        Winter rail
        <br />
        intelligence
      </h2>
      <ul className="feature-list">
        {FEATURES.map(({ icon: Icon, title, text }) => (
          <li key={title} className="feature-item">
            <span className="feature-icon" aria-hidden="true">
              <Icon size={22} strokeWidth={1.8} />
            </span>
            <span>
              <span className="feature-name">{title}</span>
              <span className="feature-text">{text}</span>
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
