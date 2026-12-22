# OnCallSchedulePatchRequest

Partial update — omitted fields are untouched. No field may be set to an explicit ``null`` (#133): ``name``, ``timezone``, ``rotation_type`` and ``handoff_hour_utc`` are NOT NULL columns, and ``participants`` — although its ``participants_json`` column *is* nullable — is assigned through a property setter that does ``json.dumps(list(value))``, so a null raises ``TypeError`` before the handler ever commits. A roster is replaced wholesale or not at all; there is no \"clear the roster\" meaning here (an empty roster is rejected at create time by ``min_length=1``).

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**handoff_hour_utc** | **int** |  | [optional] 
**name** | **str** |  | [optional] 
**participants** | [**List[OnCallParticipant]**](OnCallParticipant.md) |  | [optional] 
**rotation_type** | **str** |  | [optional] 
**timezone** | **str** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.on_call_schedule_patch_request import OnCallSchedulePatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of OnCallSchedulePatchRequest from a JSON string
on_call_schedule_patch_request_instance = OnCallSchedulePatchRequest.from_json(json)
# print the JSON string representation of the object
print(OnCallSchedulePatchRequest.to_json())

# convert the object into a dict
on_call_schedule_patch_request_dict = on_call_schedule_patch_request_instance.to_dict()
# create an instance of OnCallSchedulePatchRequest from a dict
on_call_schedule_patch_request_from_dict = OnCallSchedulePatchRequest.from_dict(on_call_schedule_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


