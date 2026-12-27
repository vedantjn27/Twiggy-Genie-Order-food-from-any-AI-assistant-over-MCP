"""Discovery diversity and vague prompts, without model calls or database writes."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app.agent.loop import Turn
from app.agent.state import MessageInput


def test_choices_interleave_restaurants_before_repeating_one() -> None:
    rows = [
        SimpleNamespace(
            id=f"R{index:03}",
            name=f"Kitchen {index}",
            matching_dishes=[
                SimpleNamespace(id=f"D{index * 10 + dish:04}", name="Noodles", price=200)
                for dish in range(3)
            ],
        )
        for index in range(1, 4)
    ]
    turn = Turn.__new__(Turn)
    choices = turn.choices(SimpleNamespace(restaurants=rows))
    assert [item.restaurant_id for item in choices[:3]] == ["R001", "R002", "R003"]
    assert len(choices) == 9
    assert len({item.id for item in choices}) == 9
    assert len(turn.choices(SimpleNamespace(restaurants=rows[:1]))) == 3
    assert turn.choices(SimpleNamespace(restaurants=[])) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "message", ["Get something for us", "something nice", "Suggest something to eat"]
)
async def test_vague_request_asks_cuisine_before_searching(message: str) -> None:
    turn = Turn.__new__(Turn)
    turn.consent_gate = AsyncMock(return_value=None)
    turn.read_cart = AsyncMock()
    turn.clarify = AsyncMock(return_value="Choose a cuisine")
    turn.extract = AsyncMock()
    assert await turn.run(MessageInput(text=message)) == "Choose a cuisine"
    turn.clarify.assert_awaited_once_with("What cuisine are you in the mood for?")
    turn.extract.assert_not_awaited()
