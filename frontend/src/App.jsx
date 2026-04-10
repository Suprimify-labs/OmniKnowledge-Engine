import React from "react";
import { NavLink, Route, Routes } from "react-router-dom";
import SearchChat from "./pages/SearchChat.jsx";
import KnowledgeGraph from "./pages/KnowledgeGraph.jsx";
import DocumentManager from "./pages/DocumentManager.jsx";
import Analytics from "./pages/Analytics.jsx";

function Tab({ to, children }) {
  return (
    <NavLink
      to={to}
      className={({ isActive }) => `tab ${isActive ? "active" : ""}`}
      end
    >
      {children}
    </NavLink>
  );
}

export default function App() {
  return (
    <>
      <div className="topbar">
        <div className="nav">
          <div className="brand">
            <b>Enterprise Search (RAG)</b>
            <span>Chat + citations + knowledge graph</span>
          </div>
          <div className="tabs">
            <Tab to="/">Search</Tab>
            <Tab to="/documents">Documents</Tab>
            <Tab to="/graph">Knowledge Graph</Tab>
            <Tab to="/analytics">Analytics</Tab>
          </div>
        </div>
      </div>

      <div className="container">
        <Routes>
          <Route path="/" element={<SearchChat />} />
          <Route path="/documents" element={<DocumentManager />} />
          <Route path="/graph" element={<KnowledgeGraph />} />
          <Route path="/analytics" element={<Analytics />} />
        </Routes>
      </div>
    </>
  );
}

