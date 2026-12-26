from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from src.modules.assistant.application.ports.action_executor import ActionCommand
from src.modules.assistant.domain.errors import ActionNotSupportedError


class EntityActions(Protocol):
    """Everything that can be done to one kind of thing, through its own module."""

    async def run(self, command: ActionCommand) -> str | None: ...


def unsupported(command: ActionCommand) -> ActionNotSupportedError:
    return ActionNotSupportedError(command.entity, command.action)


@dataclass
class RoutingActionExecutor:
    """`ActionExecutor`: one handler per entity, each calling its module's use cases.

    The handlers translate and nothing else. A rule the module enforces (a plan
    limit, an account that still has movements) raises that module's own error and
    travels up as it is — the user reads the real reason.
    """

    handlers: Mapping[str, EntityActions]

    async def execute(self, command: ActionCommand) -> str | None:
        handler = self.handlers.get(command.entity)
        if handler is None:
            raise unsupported(command)
        return await handler.run(command)
