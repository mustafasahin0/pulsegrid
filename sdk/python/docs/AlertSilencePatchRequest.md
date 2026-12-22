# AlertSilencePatchRequest

Partial update — omitted fields are untouched; explicit nulls clear the optional scope filters (``monitor_id`` / ``match_severity`` / ``reason``).  ``name`` and ``is_active`` are NOT NULL columns and cannot be nulled: the validator below rejects them with 422 (issue #135 — before that they reached commit and raised an unhandled IntegrityError, so this docstring was promising an enforcement the code did not have).  A null window bound is a *third* case and is deliberately not rejected here: ``update_silence`` skips explicit nulls on ``starts_at`` / ``ends_at`` (\"a no-op, not a wipe\"), so the stored bound survives and the endpoint answers 200. ``test_v6_silences`` pins that convention.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ends_at** | **datetime** |  | [optional] 
**is_active** | **bool** |  | [optional] 
**match_severity** | **str** |  | [optional] 
**monitor_id** | **int** |  | [optional] 
**name** | **str** |  | [optional] 
**reason** | **str** |  | [optional] 
**starts_at** | **datetime** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.alert_silence_patch_request import AlertSilencePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of AlertSilencePatchRequest from a JSON string
alert_silence_patch_request_instance = AlertSilencePatchRequest.from_json(json)
# print the JSON string representation of the object
print(AlertSilencePatchRequest.to_json())

# convert the object into a dict
alert_silence_patch_request_dict = alert_silence_patch_request_instance.to_dict()
# create an instance of AlertSilencePatchRequest from a dict
alert_silence_patch_request_from_dict = AlertSilencePatchRequest.from_dict(alert_silence_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


