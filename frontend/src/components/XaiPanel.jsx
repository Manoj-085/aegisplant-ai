import React from "react";

export default function XaiPanel({ explanation, titlePrefix = "Explainable AI Decision Brief" }) {
  if (!explanation) return null;
  const drivers = explanation.influencing_data || [];

  return (
    <div className="xai-box">
      <h4>{titlePrefix}</h4>
      <p>
        <strong>1. What did the AI predict?</strong>
        <br />
        {explanation.what_predicted}
      </p>
      <p>
        <strong>2. Why did it make this prediction?</strong>
        <br />
        {explanation.why_predicted}
      </p>
      <p>
        <strong>3. Which data influenced the prediction?</strong>
      </p>
      <ul>
        {drivers.map((item, idx) => (
          <li key={idx}>{item}</li>
        ))}
      </ul>
      <p>
        <strong>4. What action should the manager take?</strong>
        <br />
        {explanation.recommended_action}
      </p>
      <p style={{ marginBottom: 0 }}>
        <strong>5. What could happen if ignored?</strong>
        <br />
        <span style={{ color: "#b91c1c" }}>{explanation.consequence_if_ignored}</span>
      </p>
    </div>
  );
}
