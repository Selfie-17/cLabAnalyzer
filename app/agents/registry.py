from typing import Dict, Type, List, Optional
from app.agents.base import BaseAgent


class AgentRegistry:
    """
    Central Registry for registering, discovering, and instantiating evaluation agents.
    """

    _registry: Dict[str, Type[BaseAgent]] = {}

    @classmethod
    def register(cls, agent_class: Type[BaseAgent]) -> Type[BaseAgent]:
        cls._registry[agent_class.name] = agent_class
        return agent_class

    @classmethod
    def get_agent_class(cls, agent_name: str) -> Optional[Type[BaseAgent]]:
        return cls._registry.get(agent_name)

    @classmethod
    def create_agent(cls, agent_name: str) -> Optional[BaseAgent]:
        klass = cls.get_agent_class(agent_name)
        if klass:
            return klass()
        return None

    @classmethod
    def list_agents(cls) -> List[str]:
        return list(cls._registry.keys())

    @classmethod
    def clear(cls):
        cls._registry.clear()
