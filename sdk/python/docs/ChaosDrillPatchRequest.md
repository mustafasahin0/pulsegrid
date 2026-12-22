# ChaosDrillPatchRequest

Partial update — planning fields only.  Status transitions go through ``/start`` and ``/complete`` so ``started_at`` / ``ended_at`` / ``passed`` stay consistent with the lifecycle. ``service_id`` and ``hypothesis`` are nullable columns, so an explicit ``null`` clears them; ``name`` and ``drill_type`` are NOT NULL, so an explicit ``null`` is rejected.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**drill_type** | **str** |  | [optional] 
**hypothesis** | **str** |  | [optional] 
**name** | **str** |  | [optional] 
**service_id** | **int** |  | [optional] 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_patch_request import ChaosDrillPatchRequest

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillPatchRequest from a JSON string
chaos_drill_patch_request_instance = ChaosDrillPatchRequest.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillPatchRequest.to_json())

# convert the object into a dict
chaos_drill_patch_request_dict = chaos_drill_patch_request_instance.to_dict()
# create an instance of ChaosDrillPatchRequest from a dict
chaos_drill_patch_request_from_dict = ChaosDrillPatchRequest.from_dict(chaos_drill_patch_request_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


