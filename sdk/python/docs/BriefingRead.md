# BriefingRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**cadence** | **str** |  | 
**created_at** | **datetime** |  | 
**created_by** | **int** |  | [optional] 
**id** | **int** |  | 
**is_active** | **bool** |  | 
**last_generated_at** | **datetime** |  | [optional] 
**name** | **str** |  | 
**org_id** | **int** |  | 
**prompt** | **str** |  | 
**recipients** | **List[str]** |  | 
**report_type** | **str** |  | 
**updated_at** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.briefing_read import BriefingRead

# TODO update the JSON string below
json = "{}"
# create an instance of BriefingRead from a JSON string
briefing_read_instance = BriefingRead.from_json(json)
# print the JSON string representation of the object
print(BriefingRead.to_json())

# convert the object into a dict
briefing_read_dict = briefing_read_instance.to_dict()
# create an instance of BriefingRead from a dict
briefing_read_from_dict = BriefingRead.from_dict(briefing_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


