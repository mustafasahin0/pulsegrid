# IncidentMetricsResponse

Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA compliance breakdown by severity.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**acknowledged_incidents** | **int** |  | 
**by_severity** | [**List[SeveritySlaMetrics]**](SeveritySlaMetrics.md) |  | 
**mtta_minutes** | **float** |  | 
**mttr_minutes** | **float** |  | 
**resolved_incidents** | **int** |  | 
**total_incidents** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.incident_metrics_response import IncidentMetricsResponse

# TODO update the JSON string below
json = "{}"
# create an instance of IncidentMetricsResponse from a JSON string
incident_metrics_response_instance = IncidentMetricsResponse.from_json(json)
# print the JSON string representation of the object
print(IncidentMetricsResponse.to_json())

# convert the object into a dict
incident_metrics_response_dict = incident_metrics_response_instance.to_dict()
# create an instance of IncidentMetricsResponse from a dict
incident_metrics_response_from_dict = IncidentMetricsResponse.from_dict(incident_metrics_response_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


