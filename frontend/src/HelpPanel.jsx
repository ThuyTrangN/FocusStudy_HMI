import React, { useState } from 'react';
import { Icon } from './Brand';
import { faqs, helpTopics, quickStart } from './helpContent';

function QuickStart({ onNavigate }) {
  return (
    <section className="fs-card help-quick-start" aria-labelledby="help-quick-start-title">
      <h2 id="help-quick-start-title">{quickStart.title}</h2>
      <ol>
        {quickStart.steps.map(step => (
          <li key={step.title}>
            <strong>{step.title}</strong>
            <p>{step.text}</p>
          </li>
        ))}
      </ol>
      <button type="button" className="primary" onClick={() => onNavigate('sessions')}>
        Mở Phiên học <Icon name="arrow" />
      </button>
    </section>
  );
}

export default function HelpPanel({ onNavigate }) {
  const [topic, setTopic] = useState('');

  return (
    <section className="help-page">
      <div className="fs-page-heading"><div><h1>Trợ giúp</h1></div></div>
      <QuickStart onNavigate={onNavigate} />
      <section aria-labelledby="help-topics-heading">
        <h2 id="help-topics-heading">Hướng dẫn theo chủ đề</h2>
        <div className="help-topic-grid">
          {helpTopics.map(item => (
            <button key={item.id} type="button" id={`help-topic-${item.id}`}
              aria-controls={`help-guide-${item.id}`} aria-expanded={topic === item.id}
              onClick={() => setTopic(topic === item.id ? '' : item.id)}>
              <Icon name={item.icon} />
              <strong>{item.title}</strong>
              <Icon name={topic === item.id ? 'down' : 'right'} />
            </button>
          ))}
        </div>
        {helpTopics.map(item => (
          <article key={item.id} id={`help-guide-${item.id}`} aria-labelledby={`help-topic-${item.id}`}
            hidden={topic !== item.id} className="fs-card help-guide">
            <h3>{item.title}</h3>
            {item.sections.map((section, index) => (
              <React.Fragment key={section.title || section.text || index}>
                {section.title && <h4>{section.title}</h4>}
                {section.text && <p>{section.text}</p>}
                {section.bullets && <ul>{section.bullets.map(item => <li key={item}>{item}</li>)}</ul>}
                {section.items && <ol>{section.items.map(step => <li key={step}>{step}</li>)}</ol>}
              </React.Fragment>
            ))}
            <button type="button" onClick={() => onNavigate(item.route)}>
              {item.action} <Icon name="arrow" />
            </button>
          </article>
        ))}
      </section>
      <section aria-labelledby="help-faq-heading">
        <h2 id="help-faq-heading">Câu hỏi thường gặp</h2>
        <div className="help-faq">
          {faqs.map(item => (
            <details key={item.title}>
              <summary>{item.title}<Icon name="down" /></summary>
              <p>{item.text}</p>
            </details>
          ))}
        </div>
      </section>
    </section>
  );
}
