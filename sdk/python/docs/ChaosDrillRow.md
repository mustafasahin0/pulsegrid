# ChaosDrillRow


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**created_at** | **datetime** |  | 
**created_by_id** | **int** |  | [optional] 
**drill_type** | **str** |  | 
**ended_at** | **datetime** |  | [optional] 
**hypothesis** | **str** |  | [optional] 
**id** | **int** |  | 
**name** | **str** |  | 
**org_id** | **int** |  | 
**outcome_notes** | **str** |  | [optional] 
**passed** | **bool** |  | [optional] 
**service_id** | **int** |  | [optional] 
**started_at** | **datetime** |  | [optional] 
**status** | **str** |  | 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_row import ChaosDrillRow

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillRow from a JSON string
chaos_drill_row_instance = ChaosDrillRow.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillRow.to_json())

# convert the object into a dict
chaos_drill_row_dict = chaos_drill_row_instance.to_dict()
# create an instance of ChaosDrillRow from a dict
chaos_drill_row_from_dict = ChaosDrillRow.from_dict(chaos_drill_row_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


