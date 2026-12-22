# ChaosDrillSummary

Org-wide drill statistics.  ``pass_rate`` is the percent of *completed* drills that passed (rounded to one decimal), or ``None`` when nothing has completed yet — no data, not a zero percent pass rate.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**completed** | **int** |  | 
**failed** | **int** |  | 
**pass_rate** | **float** |  | 
**passed** | **int** |  | 
**planned** | **int** |  | 
**running** | **int** |  | 
**total** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.chaos_drill_summary import ChaosDrillSummary

# TODO update the JSON string below
json = "{}"
# create an instance of ChaosDrillSummary from a JSON string
chaos_drill_summary_instance = ChaosDrillSummary.from_json(json)
# print the JSON string representation of the object
print(ChaosDrillSummary.to_json())

# convert the object into a dict
chaos_drill_summary_dict = chaos_drill_summary_instance.to_dict()
# create an instance of ChaosDrillSummary from a dict
chaos_drill_summary_from_dict = ChaosDrillSummary.from_dict(chaos_drill_summary_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


