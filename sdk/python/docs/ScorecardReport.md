# ScorecardReport

``GET /scorecards`` — per-service weekly scores for an org.  ``weights`` echoes the component weighting (uptime 40, error budget 25, MTTR 20, incident count 15) so clients can display the formula without hardcoding it. ``scorecards`` is ordered by group name, Ungrouped last; groups without monitors are omitted entirely.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**generated_at** | **datetime** |  | 
**scorecards** | [**List[ServiceScorecardRead]**](ServiceScorecardRead.md) |  | 
**weeks** | **int** |  | 
**weights** | **Dict[str, int]** |  | 
**window_start** | **datetime** |  | 

## Example

```python
from pulsegrid_sdk.models.scorecard_report import ScorecardReport

# TODO update the JSON string below
json = "{}"
# create an instance of ScorecardReport from a JSON string
scorecard_report_instance = ScorecardReport.from_json(json)
# print the JSON string representation of the object
print(ScorecardReport.to_json())

# convert the object into a dict
scorecard_report_dict = scorecard_report_instance.to_dict()
# create an instance of ScorecardReport from a dict
scorecard_report_from_dict = ScorecardReport.from_dict(scorecard_report_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


