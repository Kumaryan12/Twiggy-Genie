"""One authenticated Streamable HTTP client per turn or decision."""

import json
from contextlib import asynccontextmanager

import httpx2
from jsonschema import Draft202012Validator, FormatChecker
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from ..db import settings

READ = {
    "search_restaurants",
    "get_menu",
    "get_dish",
    "view_cart",
    "list_orders",
    "track_order",
}
WRITES = {
    "add_to_cart",
    "update_cart_item",
    "remove_cart_item",
    "swap_cart_item",
    "update_cart_constraints",
}
MODEL = READ | WRITES | {"preview_order", "clear_cart", "cancel_order"}
ALL = MODEL | {"place_order", "reorder_last"}
PRIVATE = {
    "expected_version",
    "idempotency_key",
    "latitude",
    "longitude",
    "personalized",
    "venue_name",
    "dish_name",
}


class Stop(Exception):
    def __init__(self, code, cuisines=()):
        self.code = code
        self.cuisines = cuisines
        super().__init__(code)


def registry(tools):
    schemas = {t.name: t.input_schema for t in tools}
    if set(schemas) != ALL or len(tools) != len(ALL):
        raise Stop("tool_contract")
    definitions = []
    for t in tools:
        schema = t.input_schema
        Draft202012Validator.check_schema(schema)
        if (
            schema.get("additionalProperties") is not False
            or schema.get("type") != "object"
            or (t.name in MODEL and set(schema.get("required", [])) & PRIVATE)
        ):
            raise Stop("tool_contract")
        if t.name in MODEL:
            public = {
                **schema,
                "properties": {
                    k: v for k, v in schema["properties"].items() if k not in PRIVATE
                },
            }
            definitions.append(
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": public,
                    },
                }
            )
    return schemas, definitions


class Commerce:
    def __init__(self, client, tools):
        self.client = client
        self.schemas, self.definitions = registry(tools)

    def validate(self, name, args):
        if (
            name not in ALL
            or len(json.dumps(args).encode()) > 4096
            or not Draft202012Validator(
                self.schemas[name], format_checker=FormatChecker()
            ).is_valid(args)
        ):
            raise Stop("invalid_arguments")

    async def call(self, name, args):
        self.validate(name, args)
        result = await self.client.call_tool(name, args, read_timeout_seconds=10)
        data = result.structured_content
        if (
            not isinstance(data, dict)
            or len(json.dumps(data)) > 262144
            or result.is_error != ("error" in data)
        ):
            raise Stop("bad_response")
        return data


def transport():
    return None


@asynccontextmanager
async def connect(auth):
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": auth},
            transport=transport(),
            timeout=12,
            follow_redirects=False,
            trust_env=False,
        ) as http,
        Client(
            streamable_http_client(settings.genie_mcp_url, http_client=http),
            read_timeout_seconds=12,
        ) as client,
    ):
        yield Commerce(client, (await client.list_tools()).tools)
