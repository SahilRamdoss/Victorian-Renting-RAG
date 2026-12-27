import tiktoken
from typing import Tuple

class TokenBudget:

    def __init__(self, max_tokens_per_request: int = 4000):
        self.__max_tokens_per_request = max_tokens_per_request
        self.__encoding = tiktoken.get_encoding("o200k_base")
        self.__usage = {
            "total_input": 0,
            "total_output":0,
            "requests":0
        }

    def get_token_count(self, text: str) -> int:
        return len(self.__encoding.encode_ordinary(text))

    def check_budget(self, text: str) -> Tuple[bool, int]:
        token_count = self.get_token_count(text)

        return (token_count <= self.__max_tokens_per_request, token_count)

    def record_usage(self, input_tokens: int, output_tokens: int):
        self.__usage["total_input"] += input_tokens
        self.__usage["total_output"] += output_tokens
        self.__usage["requests"] += 1

    @property
    def get_stats(self) -> dict:
        return {
            **self.__usage,
            "total_tokens": self.__usage["total_input"] + self.__usage["total_output"],
            "avg_per_request": (
                (self.__usage["total_input"] + self.__usage["total_output"])
                / max(self.__usage["requests"], 1)
            ),
        }


    