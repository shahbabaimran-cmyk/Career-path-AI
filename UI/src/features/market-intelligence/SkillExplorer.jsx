import { useState } from "react";

const GROUPS = {
  "Programming languages": ["python", "javascript", "typescript", "sql", "html", "css"],
  "Frameworks and libraries": ["react", "nextjs", "nodejs", "express", "fastapi", "django", "pytorch", "tensorflow", "langchain", "langgraph"],
};
const categoryOf = (id) => Object.keys(GROUPS).find((name) => GROUPS[name].includes(id.toLowerCase().replace(/[^a-z]/g, ""))) || "Tools and concepts";

export default function SkillExplorer({ skills }) {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("All");
  const [sort, setSort] = useState("demand");
  const rows = [...new Map(skills.filter((s) => s.total_jobs > 0).map((s) => [s.name, s])).values()]
    .filter((s) => s.name.toLowerCase().includes(query.toLowerCase()))
    .filter((s) => category === "All" || categoryOf(s.name) === category)
    .sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : b.demand_percent - a.demand_percent));

  return (
    <section className="agent-panel market-requirements">
      <h2>Skills in job postings</h2>
      <div className="agent-controls">
        <input className="agent-select" aria-label="Search skills" placeholder="Search skills" value={query} onChange={(e) => setQuery(e.target.value)} />
        <select className="agent-select" aria-label="Category" value={category} onChange={(e) => setCategory(e.target.value)}>
          {["All", ...Object.keys(GROUPS), "Tools and concepts"].map((name) => <option key={name}>{name}</option>)}
        </select>
        <select className="agent-select" aria-label="Sort" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="demand">Most requested</option>
          <option value="name">Name</option>
        </select>
      </div>
      {rows.length === 0 ? <p className="agent-muted">No matching skills.</p> : (
        <table className="skill-table">
          <thead><tr><th>Skill</th><th>Category</th><th>Jobs</th></tr></thead>
          <tbody>
            {rows.map((s) => (
              <tr key={s.name}><td>{s.name}</td><td>{categoryOf(s.name)}</td><td>{s.total_jobs} of {s.denominator_jobs}</td></tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
