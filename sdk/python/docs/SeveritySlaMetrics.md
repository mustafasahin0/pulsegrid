# SeveritySlaMetrics

SLA compliance for one severity bucket.  Rates are percentages over the incidents that have the relevant timestamp (acked / resolved); unacked or unresolved incidents count toward neither side and the rate stays None when there are no samples. Targets come from the org's policy row or the defaults.

## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**ack_compliance_rate** | **float** |  | 
**ack_compliant** | **int** |  | 
**ack_target_minutes** | **int** |  | 
**ack_violations** | **int** |  | 
**resolve_compliance_rate** | **float** |  | 
**resolve_compliant** | **int** |  | 
**resolve_target_minutes** | **int** |  | 
**resolve_violations** | **int** |  | 
**severity** | **str** |  | 
**total_incidents** | **int** |  | 

## Example

```python
from pulsegrid_sdk.models.severity_sla_metrics import SeveritySlaMetrics

# TODO update the JSON string below
json = "{}"
# create an instance of SeveritySlaMetrics from a JSON string
severity_sla_metrics_instance = SeveritySlaMetrics.from_json(json)
# print the JSON string representation of the object
print(SeveritySlaMetrics.to_json())

# convert the object into a dict
severity_sla_metrics_dict = severity_sla_metrics_instance.to_dict()
# create an instance of SeveritySlaMetrics from a dict
severity_sla_metrics_from_dict = SeveritySlaMetrics.from_dict(severity_sla_metrics_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


