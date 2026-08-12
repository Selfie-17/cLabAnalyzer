from typing import List, Dict, Any, Type
from collections import defaultdict, deque
from app.agents.base import BaseAgent
from app.agents.registry import AgentRegistry


class AgentRouter:
    """
    Dependency-aware router and execution order planner for A1–A11 evaluation pipeline.
    """

    @classmethod
    def get_execution_order(cls, agent_names: List[str]) -> List[str]:
        """Returns topological ordering of requested agents based on dependencies."""
        graph = defaultdict(list)
        in_degree = defaultdict(int)

        for name in agent_names:
            if name not in in_degree:
                in_degree[name] = 0

            klass = AgentRegistry.get_agent_class(name)
            if klass:
                for dep in klass.dependencies:
                    if dep in agent_names:
                        graph[dep].append(name)
                        in_degree[name] += 1

        queue = deque([node for node in agent_names if in_degree[node] == 0])
        ordered = []

        while queue:
            node = queue.popleft()
            ordered.append(node)
            for neighbor in graph[node]:
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        # If circular dependency or missing nodes
        if len(ordered) != len(agent_names):
            return agent_names

        return ordered

    @classmethod
    def should_escalate_to_tier2(cls, agent_name: str, result_dict: Dict[str, Any]) -> bool:
        """Determines whether reasoning should escalate to Tier-2 model."""
        if result_dict.get("ub_suspected", False):
            return True
        if result_dict.get("confidence", 1.0) < 0.70:
            return True
        if result_dict.get("novelty_candidate", False):
            return True
        return False
