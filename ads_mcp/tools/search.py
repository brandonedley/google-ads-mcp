# Copyright 2025 Google LLC.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tools for exposing the API Search method and field discovery to the MCP server."""

import json
from typing import Any, Dict, List
from ads_mcp.coordinator import mcp
import ads_mcp.utils as utils


# ---------------------------------------------------------------------------
# Lazy-loaded GAQL reference (loaded once on first lookup call, not at startup)
# ---------------------------------------------------------------------------
_gaql_data: List[Dict] | None = None


def _load_gaql_data() -> List[Dict]:
    """Load and cache the GAQL resources reference on first use."""
    global _gaql_data
    if _gaql_data is None:
        try:
            with open(utils.get_gaql_resources_filepath(), "r") as f:
                _gaql_data = json.load(f)
        except FileNotFoundError:
            utils.logger.error("gaql_resources.json not found.")
            _gaql_data = []
    return _gaql_data


# ---------------------------------------------------------------------------
# Tool 1: list_resources — lightweight discovery (returns ~178 names)
# ---------------------------------------------------------------------------
@mcp.tool()
def list_resources() -> List[str]:
    """Returns all available Google Ads GAQL resource names.

    Call this first to discover which resources exist before querying.
    Then call get_resource_fields(resource) to see selectable/filterable/sortable fields.
    """
    data = _load_gaql_data()
    return [entry["resource"] for entry in data]


# ---------------------------------------------------------------------------
# Tool 2: get_resource_fields — on-demand field lookup for one resource
# ---------------------------------------------------------------------------
@mcp.tool()
def get_resource_fields(resource: str) -> Dict[str, Any]:
    """Returns selectable, filterable, and sortable fields for a specific Google Ads resource.

    Args:
        resource: The resource name (e.g. 'campaign', 'ad_group', 'ad_group_ad').
                  Use list_resources() to see all available resource names.

    Returns a dict with keys: resource, selectable, filterable, sortable.
    Fields are fully qualified (e.g. 'campaign.name', 'metrics.clicks').
    Use selectable fields in the 'fields' param of search().
    Use filterable fields in 'conditions'.
    Use sortable fields in 'orderings'.
    """
    data = _load_gaql_data()
    for entry in data:
        if entry["resource"] == resource:
            return entry
    return {"error": f"Resource '{resource}' not found. Use list_resources() to see valid names."}


# ---------------------------------------------------------------------------
# Tool 3: search — the actual GAQL query executor (description is now tiny)
# ---------------------------------------------------------------------------
def search(
    customer_id: str,
    fields: List[str],
    resource: str,
    conditions: List[str] = None,
    orderings: List[str] = None,
    limit: int | str = None,
) -> List[Dict[str, Any]]:
    """Fetches data from the Google Ads API using the search method

    Args:
        customer_id: The id of the customer
        fields: The fields to fetch
        resource: The resource to return fields from
        conditions: List of conditions to filter the data, combined using AND clauses
        orderings: How the data is ordered
        limit: The maximum number of rows to return

    """

    ga_service = utils.get_googleads_service("GoogleAdsService")

    query_parts = [f"SELECT {','.join(fields)} FROM {resource}"]

    if conditions:
        query_parts.append(f" WHERE {' AND '.join(conditions)}")

    if orderings:
        query_parts.append(f" ORDER BY {','.join(orderings)}")

    if limit:
        query_parts.append(f" LIMIT {limit}")

    query = "".join(query_parts)
    utils.logger.info(f"ads_mcp.search query {query}")

    query_result = ga_service.search_stream(
        customer_id=customer_id, query=query
    )

    final_output: List = []
    for batch in query_result:
        for row in batch.results:
            final_output.append(
                utils.format_output_row(row, batch.field_mask.paths)
            )
    return final_output


_SEARCH_DESCRIPTION = """Fetches data from the Google Ads API using GAQL (Google Ads Query Language).

IMPORTANT: Before calling search(), use get_resource_fields(resource) to discover valid field names.

### Workflow
1. Call list_resources() to find the resource name
2. Call get_resource_fields(resource) to get selectable/filterable/sortable fields
3. Call search() with the correct fields

### Hints
- Grammar: https://developers.google.com/google-ads/api/docs/query/grammar
- Resources: https://developers.google.com/google-ads/api/fields/v21/overview
- For Conversion issues try: offline_conversion_upload_conversion_action_summary

### customer_id
- Must be a string of numbers without punctuation
- If presented as 123-456-7890, remove hyphens: 1234567890

### Dates
- Format: YYYY-MM-DD (must include dashes)
- Date literals from the Grammar must NEVER be used
- Date ranges must be finite with start and end date

### Limits
- Requests to change_event must specify LIMIT <= 10000

### Conversions
- https://developers.google.com/google-ads/api/docs/conversions/upload-summaries
"""

mcp.add_tool(
    search,
    title="Fetches data from the Google Ads API using the search method",
    description=_SEARCH_DESCRIPTION,
)
