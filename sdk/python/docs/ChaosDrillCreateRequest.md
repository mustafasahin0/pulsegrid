# ChaosDrillCreateRequest

Plan a drill.  Only the planning parameters live here — the lifecycle fields (``status`` / ``started_at`` / ``ended_at`` / ``passed`` / ``outcome_notes``) are written exclusively by ``/start`` and ``/complete``, never from client input.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**drill_type** | **str** |  | [optional] [default to 'failover']
**hypothesis** | **str** |  | [optional] 
**name** | **str** |  | 
**service_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_create_request import ChaosDrillCreateRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillCreateRequest from a JSON string
chaos_drill_create_request_instance = ChaosDrillCreateRequest.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillCreateRequest.to_json())

# convert the object into a dict
chaos_drill_create_request_dict = chaos_drill_create_request_instance.to_dict()
# create an instance of ChaosDrillCreateRequest from a dict
chaos_drill_create_request_from_dict = ChaosDrillCreateRequest.from_dict(chaos_drill_create_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


