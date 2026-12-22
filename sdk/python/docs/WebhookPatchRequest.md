# WebhookPatchRequest

Partial update — omitted fields are untouched.  Only ``url`` and ``is_active`` are NOT NULL columns and so reject an explicit ``null`` (#133). The others are deliberately nullable and stay clearable: ``name`` (a nullable column), ``events`` (``events_json`` NULL means \"subscribed to every event\" — the pre-V5.3 dispatch behaviour, and the way a caller unsubscribes from everything), and ``max_attempts`` (the router pops an explicit null as \"leave unchanged\" rather than rejecting it).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**events** | **List[str]** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**max_attempts** | **int** |  | [optional] 
**name** | **str** |  | [optional] 
**url** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.webhook_patch_request import WebhookPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of WebhookPatchRequest from a JSON string
webhook_patch_request_instance = WebhookPatchRequest.from_json(json)
# print the JSON string representation of the object
print(WebhookPatchRequest.to_json())

# convert the object into a dict
webhook_patch_request_dict = webhook_patch_request_instance.to_dict()
# create an instance of WebhookPatchRequest from a dict
webhook_patch_request_from_dict = WebhookPatchRequest.from_dict(webhook_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


