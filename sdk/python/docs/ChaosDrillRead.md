# ChaosDrillRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | 
**drill_type** | **str** |  | 
**ended_at** | **datetime** |  | 
**hypothesis** | **str** |  | 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**outcome_notes** | **str** |  | 
**passed** | **bool** |  | 
**service_id** | **int** |  | 
**started_at** | **datetime** |  | 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_read import ChaosDrillRead

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillRead from a JSON string
chaos_drill_read_instance = ChaosDrillRead.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillRead.to_json())

# convert the object into a dict
chaos_drill_read_dict = chaos_drill_read_instance.to_dict()
# create an instance of ChaosDrillRead from a dict
chaos_drill_read_from_dict = ChaosDrillRead.from_dict(chaos_drill_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


