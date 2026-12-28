# BriefingRunRead


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**briefing_id** | **int** |  | [optional] 
**created_at** | **datetime** |  | 
**id** | **int** |  | 
**period_end** | **datetime** |  | 
**period_start** | **datetime** |  | 
**status** | **str** |  | 
**summary** | **object** |  | 

## Example

```python
from pulsegrid_sdk.models.briefing_run_read import BriefingRunRead

# TODO update the JSON string below
json = "{}"
# create an instance of BriefingRunRead from a JSON string
briefing_run_read_instance = BriefingRunRead.from_json(json)
# print the JSON string representation of the object
print(BriefingRunRead.to_json())

# convert the object into a dict
briefing_run_read_dict = briefing_run_read_instance.to_dict()
# create an instance of BriefingRunRead from a dict
briefing_run_read_from_dict = BriefingRunRead.from_dict(briefing_run_read_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


